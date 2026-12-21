"""Ties the world, the job board, the fellas and the economy together."""

import json
from collections import Counter, deque

from game.core.clock import TICK_RATE
from game.core.economy import Economy, load_items
from game.core.fella import Fella, FellaRules, FellaType, load_fella_rules, load_fella_types
from game.core.leisure import Leisure
from game.core.pathfind import Pathfinder
from game.core.paths import resource_path
from game.core.production import KEEP_LIMIT, OUTPUT_LIMIT, Production, Recipe, reserved_items
from game.core.progression import Progression
from game.core.tasks import JOBS, TaskBoard, TaskType
from game.core.world import World

DATA = resource_path("data")
START_FILE = DATA / "start.json"
SHOP_FILE = DATA / "shop.json"


class Simulation:
    def __init__(self, world: World | None = None, rules: FellaRules | None = None,
                 starter_buildings: bool = True):
        self.world = world or World()
        self.rules = rules or load_fella_rules()
        start = json.loads(START_FILE.read_text(encoding="utf-8"))
        self.economy = Economy(load_items(self.world.crops), start["gold"])
        shop = json.loads(SHOP_FILE.read_text(encoding="utf-8"))
        self.land_base: float = shop["land_base"]
        self.land_growth: float = shop["land_growth"]
        self.land_price = 0
        self._update_land_price()
        self.refund_share: float = shop["demolish_refund"]
        self.cozy_repeats: int = shop["cozy_repeats"]
        self.cozy_max: int = shop["cozy_max"]
        self.unlocked = {crop.id for crop in self.world.crops.values() if not crop.unlock_cost}
        self.progress = Progression()
        self.progress.set("crops_unlocked", len(self.unlocked))
        self.fella_types = load_fella_types()
        self.production: dict[str, Production] = {}    # by building id
        self.board = TaskBoard(self.world, self.can_afford_seed, self.production,
                               self.economy.storage, self.economy.only)
        self.paths = Pathfinder(self.world)
        self.fellas: list[Fella] = []
        self.leisure = Leisure(self.world.seed)
        # What just happened, as (kind, x, y) in tiles, for effects. Old entries fall out.
        self.events: deque[tuple[str, float, float]] = deque(maxlen=64)
        self.ticks = 0
        self.harvested: Counter[str] = Counter()    # crop id -> count, all time

        if starter_buildings:
            # Positions count from the top-left corner of the starting land.
            corner = next(tile for tile in self.world.tiles if tile.owned)
            for entry in start["buildings"]:
                dx, dy = entry["at"]
                if not self.world.add_building(entry["type"], corner.x + dx, corner.y + dy):
                    raise ValueError(f"start.json: no room for {entry}")
        cx, cy = self.world.width // 2, self.world.height // 2
        for i, (name, priority) in enumerate(self.rules.starters):
            self.add_fella(name, (cx - 1 + i % 2, cy), priority)
        self.scan()

    def add_fella(self, name: str, cell: tuple[int, int],
                  priority: tuple[TaskType, ...] = JOBS, type_id: str = "farmhand") -> Fella:
        fella = Fella(len(self.fellas), name, cell, self.rules, priority,
                      self.fella_types[type_id])
        self.fellas.append(fella)
        self.progress.set("fellas_owned", len(self.fellas))
        return fella

    @property
    def can_sell(self) -> bool:
        return any(b.type.sells for b in self.world.buildings.values())

    def sell_all(self) -> int:
        """Sell everything in storage. Needs a market stall."""
        return self.economy.sell_all() if self.can_sell else 0

    # Seeds. When money runs out, starter crops are planted for whatever is left,
    # so a farm can never get stuck with no gold and nothing growing.

    def seed_price(self, crop_id: str) -> int:
        crop = self.world.crops[crop_id]
        return min(crop.seed_cost, self.economy.gold) if not crop.unlock_cost else crop.seed_cost

    def can_afford_seed(self, crop_id: str) -> bool:
        return self.seed_price(crop_id) <= self.economy.gold

    # Player actions. Each `why_not_...` gives the reason it is not allowed, or "" if it is,
    # so the UI can explain itself. The action checks again and returns whether it happened.

    def why_not_unlock(self, crop_id: str) -> str:
        if crop_id in self.unlocked:
            return "Already unlocked"
        missing = self.missing_harvests(crop_id)
        if missing:
            other, have, need = missing
            return f"First harvest {need} {self.world.crops[other].name} ({have} so far)"
        return self._why_not_pay(self.world.crops[crop_id].unlock_cost)

    def missing_harvests(self, crop_id: str) -> tuple[str, int, int] | None:
        """The first unmet harvest goal before unlocking, as (crop id, have, need)."""
        for other, need in (self.world.crops[crop_id].unlock_requires or {}).items():
            if self.harvested[other] < need:
                return other, self.harvested[other], need
        return None

    def unlock_crop(self, crop_id: str) -> bool:
        if self.why_not_unlock(crop_id):
            return False
        self.economy.spend(self.world.crops[crop_id].unlock_cost)
        self.unlocked.add(crop_id)
        self.progress.set("crops_unlocked", len(self.unlocked))
        return True

    def why_not_buy_land(self, x: int, y: int) -> str:
        tile = self.world.get(x, y)
        if tile is None:
            return "Nothing there"
        if tile.owned:
            return "You own this"
        if not self.world.touches_owned(x, y):
            return "Must touch your land"
        return self._why_not_pay(self.land_price)

    def buy_land(self, x: int, y: int) -> bool:
        if self.why_not_buy_land(x, y):
            return False
        self.economy.spend(self.land_price)
        self.world.own(x, y)
        self._update_land_price()
        self.progress.add("land_bought")
        return True

    def _update_land_price(self) -> None:
        """Every tile makes the next one a little more expensive."""
        self.land_price = round(self.land_base * self.land_growth ** self.world.owned_count)

    def why_not_build(self, type_id: str, x: int, y: int, moving: str | None = None,
                      turns: int = 0) -> str:
        """`moving` is the id of an existing building being moved, which is free."""
        kind = self.world.building_types[type_id]
        w, h = kind.turned_size(turns)
        if not self.world.can_place(x, y, w, h, ignore=moving):
            return "Does not fit here"
        for fella in self.fellas:
            spots = {fella.cell, (round(fella.x), round(fella.y))}
            if any(x <= fx < x + w and y <= fy < y + h for fx, fy in spots):
                return f"{fella.name} is in the way"
        return "" if moving else self._why_not_pay(kind.cost)

    def build(self, type_id: str, x: int, y: int, turns: int = 0) -> bool:
        if self.why_not_build(type_id, x, y, turns=turns):
            return False
        self.economy.spend(self.world.building_types[type_id].cost)
        self.world.add_building(type_id, x, y, turns)
        self.events.append(("build", x, y))
        if self.world.building_types[type_id].decoration:
            self.progress.add("decorations_placed")
        self._sync_production()
        return True

    def move_building(self, building_id: str, x: int, y: int, turns: int | None = None) -> bool:
        """`turns` is how it faces afterwards, by default as before."""
        building = self.world.buildings[building_id]
        turns = building.turns if turns is None else turns
        if self.why_not_build(building.type.id, x, y, moving=building_id, turns=turns):
            return False
        for fella in self.fellas:
            if fella.seat and fella.seat[0] == building_id:
                fella.stop_leisure()
        return self.world.move_building(building_id, x, y, turns)

    def _way_to_turn(self, building_id: str) -> tuple[int, int, int] | None:
        """(x, y, turns) after turning on the spot. A long building may shift to a tile next
        to it, or turn halfway, if there is no room."""
        old = self.world.buildings[building_id]
        (w, h), (new_w, new_h) = old.size, old.size[::-1]
        ways = [(old.x + dx, old.y + dy, old.turns + 1)
                for dy in sorted(range(min(0, h - new_h), max(0, h - new_h) + 1), key=abs)
                for dx in sorted(range(min(0, w - new_w), max(0, w - new_w) + 1), key=abs)]
        return next((way for way in ways + [(old.x, old.y, old.turns + 2)]
                     if not self.why_not_build(old.type.id, *way[:2], moving=building_id,
                                               turns=way[2])), None)

    def why_not_turn(self, building_id: str) -> str:
        return "" if self._way_to_turn(building_id) else "No room to rotate"

    def turn_building(self, building_id: str) -> bool:
        """Turn it clockwise where it stands. Free, like moving."""
        way = self._way_to_turn(building_id)
        return way is not None and self.move_building(building_id, *way)

    def refund(self, building_id: str) -> int:
        return int(self.world.buildings[building_id].type.cost * self.refund_share)

    def why_not_demolish(self, building_id: str) -> str:
        kind = self.world.buildings[building_id].type
        others = [b.type for b in self.world.buildings.values() if b.id != building_id]
        if kind.stores and not any(t.stores for t in others):
            return "You need at least one crate"
        if kind.sells and not any(t.sells for t in others):
            return "You need at least one stall"
        return ""

    def demolish(self, building_id: str) -> bool:
        if self.why_not_demolish(building_id):
            return False
        self.economy.gold += self.refund(building_id)
        self.economy.refunded += self.refund(building_id)
        building = self.world.buildings[building_id]
        self.events.append(("demolish", building.x, building.y))
        self.world.remove_building(building_id)
        production = self.production.pop(building_id, None)
        if production:
            production.empty_out().move_to(self.economy.storage)
        return True

    @property
    def coziness(self) -> int:
        """Percent added to prices. Only the first few of each decoration count,
        so a varied garden beats a field of fences."""
        counts = Counter(b.type.id for b in self.world.buildings.values())
        kinds = self.world.building_types
        return min(self.cozy_max, sum(kinds[type_id].cozy * min(n, self.cozy_repeats)
                                      for type_id, n in counts.items()))

    # Production

    def _sync_production(self) -> None:
        """Give every building with recipes its Production, and forget removed ones."""
        for building_id in [b for b in self.production if b not in self.world.buildings]:
            del self.production[building_id]
        only, standing = self.economy.only, self.world.buildings
        for item_id in [i for i, building_id in only.items() if building_id not in standing]:
            del only[item_id]
        for building in self.world.buildings.values():
            kind = building.type
            if building.id in self.production or not (kind.recipes or kind.crafts_fellas):
                continue
            recipes = [Recipe.from_json(data) for data in kind.recipes]
            if kind.crafts_fellas:
                recipes += [Recipe(t.craft, {}, self.rules.craft_seconds, fella=t.id)
                            for t in self.fella_types.values()]
            keeps = frozenset(i for r in recipes for i in r.outputs if not self.economy.items[i].price)
            self.production[building.id] = Production(recipes, None if recipes[0].fella else 0,
                                                      keeps=keeps)

    @property
    def fella_limit(self) -> int:
        return self.rules.limit + sum(b.type.beds for b in self.world.buildings.values())

    def why_not_choose(self, building_id: str, index: int | None) -> str:
        """Whether a building may switch to this recipe. None pauses it."""
        production = self.production[building_id]
        recipe = None if index is None else production.recipes[index]
        if recipe is None or recipe.fella is None:
            return ""
        coming = sum(bool(p.running and p.running.fella)
                     + bool(p is not production and p.recipe and p.recipe.fella)
                     for p in self.production.values())
        if len(self.fellas) + coming >= self.fella_limit:
            return "No free bed. Build a cottage"
        # Parts come from a workshop, so waiting for them could block the only one.
        for item_id, n in recipe.inputs.items():
            if not self.economy.items[item_id].price:
                have = self.economy.storage[item_id] + production.have(item_id)
                if have < n:
                    return f"First make {n} {self.economy.items[item_id].name} ({have} so far)"
        return ""

    def choose_recipe(self, building_id: str, index: int | None) -> bool:
        if self.why_not_choose(building_id, index):
            return False
        self.production[building_id].choose(index)
        return True

    def production_status(self, building_id: str) -> str:
        """One line for the UI about what a building is doing."""
        production, items = self.production[building_id], self.economy.items
        if production.running:
            made = production.running
            what = (self.fella_types[made.fella].name if made.fella
                    else items[next(iter(made.outputs))].name)
            return f"Making {what}, {production.share_done:.0%}"
        if production.recipe is None:
            return "Paused"
        if production.enough:
            return "Enough in stock"
        missing = production.missing()
        if missing:
            return "Needs " + ", ".join(f"{n} {items[i].name}" for i, n in missing.items())
        return "Full, waiting for pickup" if production.output.total >= OUTPUT_LIMIT else "Starting"

    def _produce(self) -> None:
        for building_id, production in list(self.production.items()):
            done = production.tick()
            if done is None:
                continue
            if done.fella:
                self._spawn(done.fella, building_id)
            else:
                self.progress.add("products_made", sum(done.outputs.values()))

    def _spawn(self, type_id: str, building_id: str) -> Fella:
        """A finished fella steps out next to the workshop."""
        cells = self.world.access_cells(self.world.buildings[building_id])
        used = {fella.name for fella in self.fellas}
        name = next((n for n in self.rules.names if n not in used), None)
        name = name or f"Fella {len(self.fellas) + 1}"
        cell = cells[0] if cells else self.fellas[0].cell
        self.events.append(("fella", *cell))
        return self.add_fella(name, cell,
                              self.fella_types[type_id].priority, type_id)

    def owned(self, item_id: str) -> int:
        """In storage, and kept inside the buildings that made them."""
        return self.economy.storage[item_id] + sum(
            p.stored[item_id] for p in self.production.values())

    def put_away(self) -> None:
        """Parts in storage go into a building that keeps them (after the time away)."""
        storage = self.economy.storage
        for production in self.production.values():
            for item_id in production.keeps:
                production.stored.add(item_id, storage.take(item_id, storage[item_id]))

    def update_reserves(self) -> None:
        """Which buildings have made enough, what may not be sold, and the price bonus."""
        items = self.economy.items
        for production in self.production.values():
            made = production.recipe.outputs if production.recipe else {}
            production.enough = bool(made) and all(
                not items[i].price and self.owned(i) >= KEEP_LIMIT for i in made)
        self.economy.bonus = self.coziness
        self.economy.reserved = reserved_items(self.production.values())

    def scan(self) -> None:
        """Once a second: refresh jobs, sprinklers and what may be sold."""
        self._sync_production()
        self.leisure.update(self.fellas, self.paths)
        self.update_reserves()
        for building in self.world.buildings.values():
            aura = building.type.aura
            if aura and aura["kind"] == "water":
                for x, y in building.around(aura["radius"]):
                    self.world.water(x, y)
        self.board.scan()

    def _why_not_pay(self, price: int) -> str:
        return "" if price <= self.economy.gold else f"Costs {price} gold"

    def tick(self) -> None:
        if self.ticks % TICK_RATE == 0:
            self.scan()
        self.ticks += 1
        self.world.tick()
        self._produce()
        for fella in self.fellas:
            if fella.tick(self.board, self.paths):
                if fella.task.type is TaskType.FEED and not fella.fetched:
                    self._fetch(fella)
                else:
                    self._do(fella)
                    fella.finish_task(self.board)
        self.economy.tick([b for b in self.world.buildings.values() if b.type.sells])
        self.progress.set("gold_earned", self.economy.earned)

    def _fetch(self, fella: Fella) -> None:
        """FEED, first half: take what the building misses out of storage."""
        building = self.world.building_at(*fella.task.cell)
        for item_id, n in self.production[building.id].missing().items():
            n = min(n, fella.free_hands, self.board.usable(building.id, item_id))
            taken = self.economy.storage.take(item_id, n)
            fella.carrying.add(item_id, taken)
        fella.bring_ingredients()

    def _do(self, fella: Fella) -> None:
        task, world = fella.task, self.world
        if task.type is TaskType.PLANT:
            crop_id = world.get(*task.cell).planned
            self.economy.spend(self.seed_price(crop_id))
            world.plant(*task.cell, crop_id)
            self.events.append(("plant", *task.cell))
        elif task.type is TaskType.WATER:
            world.water(*task.cell)
        elif task.type is TaskType.WEED:
            world.pull_weeds(*task.cell)
            self.progress.add("weeds_pulled")
        elif task.type is TaskType.HARVEST:
            crop_id = world.harvest(*task.cell)
            self.harvested[crop_id] += 1
            self.progress.add("harvested")
            fella.carrying.add(crop_id)
            self.events.append(("harvest", *task.cell))
        elif task.type is TaskType.FEED:
            self.board.production_at(*task.cell).load(fella.carrying)
        elif task.type is TaskType.COLLECT:
            self.board.production_at(*task.cell).output.move_to(fella.carrying, fella.free_hands)
        elif task.deliver:
            fella.carrying.move_to(self.economy.storage)
        elif task.type is TaskType.CARRY:
            world.pick_up(task.cell, fella.carrying, fella.free_hands)
