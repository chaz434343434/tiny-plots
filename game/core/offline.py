"""What happened while the game was closed.

Instead of 20 ticks a second this works in steps of a minute: how much work there is,
how much the fellas can do, and what grows, gets made and gets sold with that.
The numbers in data/offline.json are tuned against real play (tests/test_offline.py).
"""

import json
from collections import Counter
from dataclasses import dataclass, field

from game.core.clock import TICK_RATE
from game.core.fella import FellaState
from game.core.paths import resource_path
from game.core.production import KEEP_LIMIT
from game.core.sim import Simulation
from game.core.tasks import FARM_TASKS, TaskType

OFFLINE_FILE = resource_path("data", "offline.json")
CARE = (TaskType.HARVEST, TaskType.WATER, TaskType.WEED, TaskType.CARRY)


@dataclass
class Summary:
    seconds: float                 # how long the game was closed
    counted: float                 # how much of that was simulated
    gold: int = 0                  # change in gold, after buying seeds
    items: Counter[str] = field(default_factory=Counter)     # harvested and made
    fellas: list[str] = field(default_factory=list)          # crafted meanwhile
    goals: list[str] = field(default_factory=list)


def catch_up(sim: Simulation, seconds: float) -> Summary | None:
    """Move the farm forward. None when too little time passed to bother."""
    rules = json.loads(OFFLINE_FILE.read_text(encoding="utf-8"))
    if seconds < rules["min_seconds"]:
        return None
    counted = int(min(seconds, rules["max_hours"] * 3600))
    summary = Summary(seconds, counted)
    gold, fellas, goals = sim.economy.gold, len(sim.fellas), len(sim.progress.done)
    _Batch(sim, rules, summary).run(counted)
    summary.gold = sim.economy.gold - gold
    summary.fellas = [f.name for f in sim.fellas[fellas:]]
    summary.goals = [sim.progress.achievements[i].name for i in sim.progress.done[goals:]]
    sim.events.clear()
    return summary


class _Batch:
    def __init__(self, sim: Simulation, rules: dict, summary: Summary):
        self.sim, self.rules, self.summary = sim, rules, summary
        self.waiting: Counter[tuple[int, int]] = Counter()   # ticks a ready crop has waited
        self.batches: Counter[str] = Counter()               # building id -> unfinished share
        self.sales = 0.0
        self.jobs: Counter[TaskType] = Counter()             # done, but not yet turned into xp

    def run(self, seconds: int) -> None:
        sim, step = self.sim, self.rules["step_seconds"]
        self._tidy_up()
        self.sprinkled = {cell for b in sim.world.buildings.values() if b.type.aura
                          for cell in b.around(b.type.aura["radius"])}
        left = seconds
        while left > 0:
            dt = min(step, left)
            left -= dt
            self._job_times()
            pace = self._pace()
            self._grow(dt, pace)
            self._make(dt, pace)
            self._sell(dt)
            self._learn()
        for tile in sim.world.planted.values():
            if tile.crop.progress and not tile.crop.ready and self._tended((tile.x, tile.y)):
                tile.crop.water = max(tile.crop.water, tile.crop.type.water_ticks // 2)
                tile.crop.weeds = False
        sim.ticks += seconds * TICK_RATE
        sim.progress.set("gold_earned", sim.economy.earned)
        sim.board.claims.clear()
        sim.put_away()
        sim.scan()

    def _tidy_up(self) -> None:
        """Bring in what was being carried or lay around, and end every job."""
        sim = self.sim
        for fella in sim.fellas:
            fella.stop_leisure()
            fella.drop_task(sim.board)
            fella.x, fella.y = map(float, fella.cell)
            fella.last_x, fella.last_y = fella.x, fella.y
            fella.state = FellaState.IDLE
            fella.carrying.move_to(sim.economy.storage)
        for pile in sim.world.piles.values():
            pile.move_to(sim.economy.storage)
        for production in sim.production.values():        # counted in storage meanwhile
            production.stored.move_to(sim.economy.storage)
        sim.world.piles.clear()

    # How much gets done

    def _job_times(self) -> None:
        """Average seconds per job, walking included; jobs nobody does are left out."""
        fellas, rules = self.sim.fellas, self.sim.rules
        self.times = {}
        for kind in rules.work_seconds:
            able = [f for f in fellas if kind in f.enabled]
            if able:
                self.times[kind] = sum(
                    rules.work_seconds[kind] / f.work_speed(kind) + 0.2
                    + self.rules["tiles_per_job"] / (rules.walk_tiles_per_second * f.type.speed)
                    for f in able) / len(able)

    def _tended(self, cell) -> bool:
        return all(kind in self.times or kind is TaskType.WATER and cell in self.sprinkled
                   for kind in CARE)

    def _pace(self) -> float:
        """1 when the fellas keep up with everything, less when there is too much work."""
        sim, times, load = self.sim, self.times, 0.0
        trip = times.get(TaskType.CARRY, 0) / sim.rules.carry_limit
        for cell, tile in sim.world.plots.items():
            if not self._tended(cell):
                continue
            crop = tile.crop.type if tile.crop else sim.world.crops[tile.planned]
            work = times[TaskType.HARVEST] + times.get(TaskType.PLANT, 0) + trip
            work += crop.weed_chance * crop.grow_seconds * times[TaskType.WEED]
            if cell not in self.sprinkled:
                work += crop.water_needed * times[TaskType.WATER]
            load += work / (crop.grow_seconds + self.rules["crop_delay_seconds"])
        for p in sim.production.values():
            if p.recipe and not p.enough:
                feeds = -(-sum(p.recipe.inputs.values()) // sim.rules.carry_limit)
                work = 2 * feeds * times.get(TaskType.FEED, 0) + times.get(TaskType.COLLECT, 0) + trip
                load += work / p.recipe.seconds
        workers = sum(bool(f.enabled) for f in sim.fellas)
        return min(1.0, workers / load) if load else 1.0

    # What comes out of it

    def _grow(self, dt: float, pace: float) -> None:
        sim, world = self.sim, self.sim.world
        delay = self.rules["crop_delay_seconds"] * TICK_RATE
        for cell, tile in list(world.plots.items()):
            if not self._tended(cell):
                crop = tile.crop               # lives on the water it still has
                if crop and not crop.ready and not crop.weeds:
                    grown = min(crop.water, round(dt * TICK_RATE))
                    crop.progress += grown
                    crop.water -= grown
                continue
            ticks = round(dt * TICK_RATE * pace)
            while ticks > 0:
                if tile.crop is None and not self._plant(cell, tile):
                    break
                crop = tile.crop
                needed = max(0, crop.type.grow_ticks - crop.progress) + delay - self.waiting[cell]
                if ticks < needed:
                    grown = min(ticks, max(0, crop.type.grow_ticks - crop.progress))
                    crop.progress += grown
                    crop.age += grown
                    self.waiting[cell] += ticks - grown
                    break
                ticks -= needed
                del self.waiting[cell]
                self._harvest(cell, crop)

    def _plant(self, cell, tile) -> bool:
        sim = self.sim
        if (TaskType.PLANT not in self.times or not tile.planned
                or not sim.can_afford_seed(tile.planned)):
            return False
        sim.economy.spend(sim.seed_price(tile.planned))
        self.jobs[TaskType.PLANT] += 1
        return sim.world.plant(*cell, tile.planned)

    def _harvest(self, cell, crop) -> None:
        sim = self.sim
        crop_id = sim.world.harvest(*cell, force=True)
        weeds = crop.type.weed_chance * crop.type.grow_seconds
        sim.economy.storage.add(crop_id)
        sim.harvested[crop_id] += 1
        self.summary.items[crop_id] += 1
        self.jobs[TaskType.HARVEST] += 1
        self.jobs[TaskType.WEED] += weeds
        self.jobs[TaskType.CARRY] += 1 / sim.rules.carry_limit
        if cell not in self.sprinkled:
            self.jobs[TaskType.WATER] += crop.type.water_needed

    def _make(self, dt: float, pace: float) -> None:
        sim, storage = self.sim, self.sim.economy.storage
        only = sim.economy.only
        for building_id, p in sorted(sim.production.items(), key=lambda entry: not entry[1].first):
            recipe = p.recipe
            if (recipe is None or TaskType.COLLECT not in self.times
                    or recipe.inputs and TaskType.FEED not in self.times):
                continue
            for item_id, n in recipe.inputs.items():       # use up what was already loaded
                storage.add(item_id, p.inputs.take(item_id, n))
            possible = min((storage[i] // n for i, n in recipe.inputs.items()), default=10**9)
            if any(only.get(i, building_id) != building_id for i in recipe.inputs):
                possible = 0
            if recipe.fella:
                possible = min(possible, 1)
            for item_id in recipe.outputs:
                if not sim.economy.items[item_id].price:
                    possible = min(possible, max(0, KEEP_LIMIT - storage[item_id]))
            self.batches[building_id] += dt * pace / recipe.seconds
            done = min(int(self.batches[building_id]), possible)
            # Without ingredients the building waits; it does not save up time.
            self.batches[building_id] = min(self.batches[building_id] - done, 1.0)
            if not done:
                continue
            for item_id, n in recipe.inputs.items():
                storage.take(item_id, n * done)
            if recipe.fella:
                p.active = None if p.recipes[0].fella else 0
                self.batches[building_id] = 0
                sim._spawn(recipe.fella, building_id)
                continue
            for item_id, n in recipe.outputs.items():
                storage.add(item_id, n * done)
                self.summary.items[item_id] += n * done
                sim.progress.add("products_made", n * done)
            limit = sim.rules.carry_limit
            self.jobs[TaskType.FEED] += done * -(-sum(recipe.inputs.values()) // limit)
            self.jobs[TaskType.COLLECT] += done / limit

    def _sell(self, dt: float) -> None:
        sim, economy = self.sim, self.sim.economy
        sim.update_reserves()
        if not economy.auto_sell:
            return
        self.sales += sum(b.type.sells["items"] * dt / b.type.sells["seconds"]
                          for b in sim.world.buildings.values() if b.type.sells)
        left = int(self.sales)
        self.sales -= left
        part = max(1, left // 10)              # always from the biggest pile, like the stalls
        while left > 0:
            stock = economy.for_sale()
            if not stock:
                break
            item_id = max(stock, key=stock.get)
            n = min(part, left, stock[item_id])
            economy.sell(item_id, n)
            left -= n

    def _learn(self) -> None:
        """Finished jobs count for goals and give the fellas practice."""
        for kind in FARM_TASKS + (TaskType.CARRY, TaskType.FEED, TaskType.COLLECT):
            count = int(self.jobs[kind])
            self.jobs[kind] -= count
            if kind is TaskType.HARVEST and count:
                self.sim.progress.add("harvested", count)
            elif kind is TaskType.WEED and count:
                self.sim.progress.add("weeds_pulled", count)
            able = [f for f in self.sim.fellas if kind in f.enabled]
            for i, fella in enumerate(able):
                fella.xp[kind] += count // len(able) + (i < count % len(able))
