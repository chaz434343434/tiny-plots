"""Ties the world, the job board, the fellas and the economy together."""

import json
from collections import Counter
from pathlib import Path

from game.core.clock import TICK_RATE
from game.core.economy import Economy, load_items
from game.core.fella import Fella, FellaRules, load_fella_rules
from game.core.pathfind import Pathfinder
from game.core.progression import Progression
from game.core.tasks import JOBS, TaskBoard, TaskType
from game.core.world import World

DATA = Path(__file__).resolve().parents[2] / "data"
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
        self.unlocked = {crop.id for crop in self.world.crops.values() if not crop.unlock_cost}
        self.progress = Progression()
        self.progress.set("crops_unlocked", len(self.unlocked))
        self.board = TaskBoard(self.world, self.can_afford_seed)
        self.paths = Pathfinder(self.world)
        self.fellas: list[Fella] = []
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

    def add_fella(self, name: str, cell: tuple[int, int],
                  priority: tuple[TaskType, ...] = JOBS) -> Fella:
        fella = Fella(len(self.fellas), name, cell, self.rules, priority)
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

    def why_not_build(self, type_id: str, x: int, y: int, moving: str | None = None) -> str:
        """`moving` is the id of an existing building being moved, which is free."""
        kind = self.world.building_types[type_id]
        w, h = kind.size
        if not self.world.can_place(x, y, w, h, ignore=moving):
            return "Does not fit here"
        for fella in self.fellas:
            spots = {fella.cell, (round(fella.x), round(fella.y))}
            if any(x <= fx < x + w and y <= fy < y + h for fx, fy in spots):
                return f"{fella.name} is in the way"
        return "" if moving else self._why_not_pay(kind.cost)

    def build(self, type_id: str, x: int, y: int) -> bool:
        if self.why_not_build(type_id, x, y):
            return False
        self.economy.spend(self.world.building_types[type_id].cost)
        self.world.add_building(type_id, x, y)
        if self.world.building_types[type_id].decoration:
            self.progress.add("decorations_placed")
        return True

    def move_building(self, building_id: str, x: int, y: int) -> bool:
        building = self.world.buildings[building_id]
        return (not self.why_not_build(building.type.id, x, y, moving=building_id)
                and self.world.move_building(building_id, x, y))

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
        self.world.remove_building(building_id)
        return True

    def _why_not_pay(self, price: int) -> str:
        return "" if price <= self.economy.gold else f"Costs {price} gold"

    def tick(self) -> None:
        if self.ticks % TICK_RATE == 0:
            self.board.scan()
        self.ticks += 1
        self.world.tick()
        for fella in self.fellas:
            if fella.tick(self.board, self.paths):
                self._do(fella)
                fella.finish_task(self.board)
        self.economy.tick([b for b in self.world.buildings.values() if b.type.sells])
        self.progress.set("gold_earned", self.economy.earned)

    def _do(self, fella: Fella) -> None:
        task, world = fella.task, self.world
        if task.type is TaskType.PLANT:
            crop_id = world.get(*task.cell).planned
            self.economy.spend(self.seed_price(crop_id))
            world.plant(*task.cell, crop_id)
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
        elif task.deliver:
            fella.carrying.move_to(self.economy.storage)
        elif task.type is TaskType.CARRY:
            world.pick_up(task.cell, fella.carrying, fella.free_hands)
