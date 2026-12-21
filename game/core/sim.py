"""Ties the world, the job board and the fellas together."""

from collections import Counter

from game.core.clock import TICK_RATE
from game.core.fella import Fella, FellaRules, load_fella_rules
from game.core.pathfind import Pathfinder
from game.core.tasks import FARM_TASKS, Task, TaskBoard, TaskType
from game.core.world import World


class Simulation:
    def __init__(self, world: World | None = None, rules: FellaRules | None = None):
        self.world = world or World()
        self.rules = rules or load_fella_rules()
        self.board = TaskBoard(self.world)
        self.paths = Pathfinder(self.world)
        self.fellas: list[Fella] = []
        self.ticks = 0
        self.harvested: Counter[str] = Counter()    # crop id -> count, until Phase 6 has storage
        cx, cy = self.world.width // 2, self.world.height // 2
        for i, (name, priority) in enumerate(self.rules.starters):
            self.add_fella(name, (cx - 1 + i % 2, cy), priority)

    def add_fella(self, name: str, cell: tuple[int, int],
                  priority: tuple[TaskType, ...] = FARM_TASKS) -> Fella:
        fella = Fella(len(self.fellas), name, cell, self.rules, priority)
        self.fellas.append(fella)
        return fella

    def tick(self) -> None:
        if self.ticks % TICK_RATE == 0:
            self.board.scan()
        self.ticks += 1
        self.world.tick()
        for fella in self.fellas:
            if fella.tick(self.board, self.paths):
                self._do(fella.task)
                fella.finish_task(self.board)

    def _do(self, task: Task) -> None:
        if task.type is TaskType.PLANT:
            self.world.plant(*task.cell, self.world.get(*task.cell).planned)
        elif task.type is TaskType.WATER:
            self.world.water(*task.cell)
        elif task.type is TaskType.WEED:
            self.world.pull_weeds(*task.cell)
        elif task.type is TaskType.HARVEST:
            self.harvested[self.world.harvest(*task.cell)] += 1
