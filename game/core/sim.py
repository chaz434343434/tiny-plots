"""Ties the world, the job board, the fellas and the economy together."""

import json
from collections import Counter
from pathlib import Path

from game.core.clock import TICK_RATE
from game.core.economy import Economy, load_items
from game.core.fella import Fella, FellaRules, load_fella_rules
from game.core.pathfind import Pathfinder
from game.core.tasks import JOBS, TaskBoard, TaskType
from game.core.world import World

START_FILE = Path(__file__).resolve().parents[2] / "data" / "start.json"


class Simulation:
    def __init__(self, world: World | None = None, rules: FellaRules | None = None,
                 starter_buildings: bool = True):
        self.world = world or World()
        self.rules = rules or load_fella_rules()
        start = json.loads(START_FILE.read_text(encoding="utf-8"))
        self.economy = Economy(load_items(self.world.crops), start["gold"])
        self.board = TaskBoard(self.world)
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
        return fella

    @property
    def can_sell(self) -> bool:
        return any(b.type.sells for b in self.world.buildings.values())

    def sell_all(self) -> int:
        """Sell everything in storage. Needs a market stall."""
        return self.economy.sell_all() if self.can_sell else 0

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

    def _do(self, fella: Fella) -> None:
        task, world = fella.task, self.world
        if task.type is TaskType.PLANT:
            world.plant(*task.cell, world.get(*task.cell).planned)
        elif task.type is TaskType.WATER:
            world.water(*task.cell)
        elif task.type is TaskType.WEED:
            world.pull_weeds(*task.cell)
        elif task.type is TaskType.HARVEST:
            crop_id = world.harvest(*task.cell)
            self.harvested[crop_id] += 1
            fella.carrying.add(crop_id)
        elif task.deliver:
            fella.carrying.move_to(self.economy.storage)
        elif task.type is TaskType.CARRY:
            world.pick_up(task.cell, fella.carrying, fella.free_hands)
