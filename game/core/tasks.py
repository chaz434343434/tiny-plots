"""Farm jobs and the board that hands them out."""

from dataclasses import dataclass
from enum import Enum

from game.core.world import World


class TaskType(Enum):
    PLANT = "plant"
    WATER = "water"
    WEED = "weed"
    HARVEST = "harvest"
    CARRY = "carry"            # Phase 6
    FISH = "fish"              # later
    CRAFT = "craft"            # Phase 9


FARM_TASKS = (TaskType.PLANT, TaskType.WATER, TaskType.WEED, TaskType.HARVEST)


@dataclass(frozen=True)
class Task:
    type: TaskType
    x: int
    y: int

    @property
    def cell(self) -> tuple[int, int]:
        return self.x, self.y


class TaskBoard:
    """Open jobs. A claim covers the whole tile, so two fellas never share one."""

    def __init__(self, world: World):
        self.world = world
        self.tasks: dict[Task, None] = {}                  # an ordered set
        self.claims: dict[tuple[int, int], tuple[Task, int]] = {}    # cell -> (task, fella id)

    def is_valid(self, task: Task) -> bool:
        """Whether the tile still needs this job."""
        tile = self.world.get(task.x, task.y)
        if tile is None:
            return False
        if task.type is TaskType.PLANT:
            return tile.planned is not None and self.world.can_place(task.x, task.y)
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
        """Rebuild the list from what the plots need right now."""
        found = (Task(kind, x, y) for x, y in self.world.plots for kind in FARM_TASKS)
        self.tasks = {task: None for task in found if self.is_valid(task)}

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
