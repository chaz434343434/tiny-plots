"""What fellas do when there is no work: sit on a bench, chat, or wave."""

import random

from game.core.clock import TICK_RATE
from game.core.fella import Fella, FellaState
from game.core.pathfind import Pathfinder

BORED_AFTER = 3            # seconds without work before they look for something nice to do
CHAT_RANGE = 3             # tiles


class Leisure:
    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def update(self, fellas: list[Fella], paths: Pathfinder) -> None:
        """Call once a second."""
        world = paths.world
        for fella in fellas:
            if fella.seat and not self._seat_exists(fella, world):
                fella.stop_leisure()           # the bench was moved or removed
            idle = fella.task is None and not fella.leisure and not fella.carrying.total
            fella.bored = fella.bored + 1 if idle else 0
        for fella in fellas:
            if fella.bored >= BORED_AFTER:
                self._entertain(fella, fellas, paths)

    @staticmethod
    def _seat_exists(fella: Fella, world) -> bool:
        building = world.buildings.get(fella.seat[0])
        return building is not None and (building.x, building.y) == fella.seat[2]

    def _entertain(self, fella: Fella, fellas: list[Fella], paths: Pathfinder) -> None:
        if self._sit(fella, fellas, paths):
            return
        friend = next((f for f in fellas if f is not fella and f.bored
                       and abs(f.x - fella.x) + abs(f.y - fella.y) <= CHAT_RANGE), None)
        if friend and self.rng.random() < 0.7:
            seconds = self.rng.randint(5, 9)
            fella.relax("chat", seconds * TICK_RATE)
            friend.relax("chat", seconds * TICK_RATE)
        elif self.rng.random() < 0.3:
            fella.relax("wave", 2 * TICK_RATE)

    def _sit(self, fella: Fella, fellas: list[Fella], paths: Pathfinder) -> bool:
        taken = {f.seat[:2] for f in fellas if f.seat}
        for bench in paths.world.buildings.values():
            for i in range(bench.type.seats):
                if (bench.id, i) in taken:
                    continue
                path = paths.path(fella.cell, *paths.world.access_cells(bench))
                if path is None:
                    break
                fella.relax("sit", self.rng.randint(15, 40) * TICK_RATE, path,
                            (bench.id, i, (bench.x, bench.y)), paths.world.walk_version)
                return True
        return False
