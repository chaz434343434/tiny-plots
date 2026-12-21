"""Farm jobs and the board that hands them out."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from game.core.economy import Inventory
from game.core.production import Production
from game.core.world import World


class TaskType(Enum):
    PLANT = "plant"
    WATER = "water"
    WEED = "weed"
    HARVEST = "harvest"
    CARRY = "carry"
    FEED = "feed"              # bring ingredients from storage to a building
    COLLECT = "collect"        # take finished goods out of a building
    FISH = "fish"              # later
    CRAFT = "craft"            # unused: workshops craft by themselves once fed

    __hash__ = object.__hash__     # Enum's own is written in Python and slow


FARM_TASKS = (TaskType.PLANT, TaskType.WATER, TaskType.WEED, TaskType.HARVEST)
JOBS = (*FARM_TASKS, TaskType.CARRY, TaskType.FEED, TaskType.COLLECT)    # everything fellas can do so far


@dataclass(frozen=True)
class Task:
    """A job on a tile. CARRY means picking up a pile there, or, with `deliver` set,
    bringing what is in the hands to the storage building there."""

    type: TaskType
    x: int
    y: int
    deliver: bool = False

    @property
    def cell(self) -> tuple[int, int]:
        return self.x, self.y


class TaskBoard:
    """Open jobs. A claim covers the whole tile, so two fellas never share one."""

    def __init__(self, world: World, can_afford_seed: Callable[[str], bool] = lambda crop_id: True,
                 production: dict[str, Production] | None = None,
                 storage: Inventory | None = None, only: dict[str, str] | None = None):
        self.world = world
        self.production = {} if production is None else production    # by building id
        self.storage = Inventory() if storage is None else storage
        self.only = {} if only is None else only           # see Economy.only
        self.can_afford_seed = can_afford_seed
        self.tasks: dict[Task, None] = {}                  # an ordered set
        self.claims: dict[tuple[int, int], tuple[Task, int]] = {}    # cell -> (task, fella id)

    def production_at(self, x: int, y: int) -> Production | None:
        building = self.world.building_at(x, y)
        return self.production.get(building.id) if building else None

    def usable(self, building_id: str, item_id: str) -> int:
        """How many of these in storage this building may have. Others wait for what the
        buildings that come first still miss."""
        if self.only.get(item_id, building_id) != building_id:
            return 0
        n = self.storage[item_id]
        if not self.production[building_id].first:
            n -= sum(p.missing().get(item_id, 0) for other, p in self.production.items()
                     if p.first and self.only.get(item_id, other) == other)
        return max(0, n)

    def is_urgent(self, task: Task) -> bool:
        """Supplies for a building that comes first go before all other work."""
        if task.type is not TaskType.FEED:
            return False
        production = self.production_at(*task.cell)
        return production is not None and production.first

    def is_valid(self, task: Task, carried: Inventory | None = None) -> bool:
        """Whether this job still makes sense. `carried` is what a fella on a FEED job
        already picked up; without it, the ingredients must be in storage."""
        if task.type in (TaskType.FEED, TaskType.COLLECT):
            production = self.production_at(task.x, task.y)
            if production is None:
                return False
            if task.type is TaskType.COLLECT:
                return production.output.total > 0
            if carried is not None and carried.total:
                return any(carried[item_id] for item_id in production.missing())
            building_id = self.world.building_at(task.x, task.y).id
            return any(self.usable(building_id, item_id) for item_id in production.missing())
        tile = self.world.get(task.x, task.y)
        if tile is None:
            return False
        if task.deliver:
            building = self.world.building_at(task.x, task.y)
            return building is not None and building.type.stores
        if task.type is TaskType.CARRY:
            return task.cell in self.world.piles and bool(self.world.storages())
        if task.type is TaskType.PLANT:
            return (tile.planned is not None and self.world.can_plant(task.x, task.y)
                    and self.can_afford_seed(tile.planned))
        crop = tile.crop
        if crop is None:
            return False
        if task.type is TaskType.HARVEST:
            return crop.ready
        if task.type is TaskType.WEED:
            return crop.weeds
        if task.type is TaskType.WATER:
            return crop.thirsty and not crop.weeds         # weeds first, or water is wasted
        return False

    def scan(self) -> None:
        """Rebuild the list from what the plots and piles need right now."""
        # Plots are most of the work, so they skip is_valid; a test keeps both in agreement.
        jobs, affordable = [], {}
        for (x, y), tile in self.world.plots.items():
            crop = tile.crop
            if crop is None:
                crop_id = tile.planned
                if crop_id not in affordable:
                    affordable[crop_id] = self.can_afford_seed(crop_id)
                if affordable[crop_id] and tile.owned and tile.occupant is None:
                    jobs.append(Task(TaskType.PLANT, x, y))
                continue
            ready = crop.progress >= crop.type.grow_ticks
            if crop.weeds:
                jobs.append(Task(TaskType.WEED, x, y))
            elif not crop.water and not ready:
                jobs.append(Task(TaskType.WATER, x, y))
            if ready:
                jobs.append(Task(TaskType.HARVEST, x, y))
        found = [Task(TaskType.CARRY, x, y) for x, y in self.world.piles]
        for building_id in self.production:
            building = self.world.buildings.get(building_id)
            if building:
                found += [Task(TaskType.FEED, building.x, building.y),
                          Task(TaskType.COLLECT, building.x, building.y)]
        self.tasks = dict.fromkeys(jobs + [task for task in found if self.is_valid(task)])

    def open_tasks(self) -> list[Task]:
        return [task for task in self.tasks if task.cell not in self.claims]

    def claim(self, task: Task, fella_id: int) -> bool:
        if task not in self.tasks or task.cell in self.claims or not self.is_valid(task):
            return False
        self.claims[task.cell] = (task, fella_id)
        return True

    def release(self, task: Task, fella_id: int) -> None:
        """Give a job back. Ignored unless this fella holds it."""
        if self.claims.get(task.cell) == (task, fella_id):
            del self.claims[task.cell]

    def complete(self, task: Task, fella_id: int) -> None:
        self.release(task, fella_id)
        self.tasks.pop(task, None)
