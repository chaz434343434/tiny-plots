"""A tiny worker: picks a job, walks there, does it, repeats."""

import json
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from game.core.clock import TICK_RATE
from game.core.economy import Inventory
from game.core.pathfind import Pathfinder
from game.core.paths import resource_path
from game.core.tasks import JOBS, Task, TaskBoard, TaskType

DATA = resource_path("data")
FELLAS_FILE = DATA / "fellas.json"
TYPES_FILE = DATA / "fella_types.json"
REST_TICKS = TICK_RATE // 2    # pause before looking again when there is no work


class FellaState(Enum):
    IDLE = "idle"
    CHOOSE_TASK = "choosing"
    PATHFIND = "planning"
    WALK = "walking"
    WORK = "working"
    DONE = "done"
    STROLL = "strolling"           # on the way to a bench
    RELAX = "relaxing"


@dataclass(frozen=True)
class FellaRules:
    walk_tiles_per_second: float
    work_seconds: dict[TaskType, float]
    xp_per_level: int
    speed_per_level: float
    max_level: int
    carry_limit: int
    limit: int                     # most fellas without any cottage
    craft_seconds: float
    names: tuple[str, ...]
    starters: tuple[tuple[str, tuple[TaskType, ...]], ...]


def load_fella_rules(path: Path = FELLAS_FILE) -> FellaRules:
    data = json.loads(path.read_text(encoding="utf-8"))
    data["work_seconds"] = {TaskType(k): v for k, v in data["work_seconds"].items()}
    data["names"] = tuple(data["names"])
    data["starters"] = tuple((s["name"], tuple(map(TaskType, s["priority"])))
                             for s in data["starters"])
    return FellaRules(**data)


@dataclass(frozen=True)
class FellaType:
    id: str
    name: str
    hat: str
    speed: float                   # walking speed factor
    task_bonus: dict[TaskType, float]
    craft: dict[str, int]          # items a workshop needs to make one

    @property
    def priority(self) -> tuple[TaskType, ...]:
        """Default job order: what they are best at first."""
        return tuple(sorted(JOBS, key=lambda kind: -self.task_bonus.get(kind, 1.0)))


def load_fella_types(path: Path = TYPES_FILE) -> dict[str, FellaType]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {type_id: FellaType(**(fields | {
        "id": type_id, "task_bonus": {TaskType(k): v for k, v in fields["task_bonus"].items()}}))
        for type_id, fields in data.items()}


PLAIN = FellaType("farmhand", "Farmhand", "straw", 1.0, {}, {})    # no bonuses


class Fella:
    def __init__(self, fella_id: int, name: str, cell: tuple[int, int], rules: FellaRules,
                 priority: tuple[TaskType, ...], kind: FellaType = PLAIN):
        self.type = kind
        self.id, self.name, self.rules = fella_id, name, rules
        self.priority = list(priority)         # most important first; the player can reorder it
        self.enabled = set(priority)
        self.xp: Counter[TaskType] = Counter()

        self.carrying = Inventory()

        self.cell = cell                       # last tile fully reached
        self.x, self.y = map(float, cell)      # position in tiles
        self.last_x, self.last_y = self.x, self.y    # one tick ago, for smooth drawing
        self.walked = 0.0                      # total distance, drives the wobble
        self.facing = 1                        # 1 right, -1 left

        self.state = FellaState.IDLE
        self.task: Task | None = None
        self.path: list[tuple[int, int]] = []
        self.path_version = -1
        self.fetched = False                   # FEED: ingredients are in hand, now deliver
        self.work_left = 0.0                   # in ticks at normal speed
        self.rest = 0
        self.bored = 0                         # seconds without work
        self.leisure = ""                      # "sit", "chat" or "wave" while not working
        self.leisure_left = 0                  # ticks
        self.seat: tuple | None = None         # (bench id, seat number, bench position)
        self.unreachable: set[Task] = set()    # skipped until the map changes
        self.unreachable_version = -1

    @property
    def free_hands(self) -> int:
        return self.rules.carry_limit - self.carrying.total

    # Skills

    def level(self, kind: TaskType) -> int:
        """Level n takes xp_per_level * (1 + 2 + ... + n) finished jobs."""
        level, needed = 0, self.rules.xp_per_level
        while level < self.rules.max_level and self.xp[kind] >= needed:
            level += 1
            needed += self.rules.xp_per_level * (level + 1)
        return level

    def xp_for_next(self, kind: TaskType) -> int | None:
        """Total finished jobs needed for the next level, or None at the top."""
        level = self.level(kind)
        if level >= self.rules.max_level:
            return None
        return self.rules.xp_per_level * (level + 1) * (level + 2) // 2

    def move_priority(self, kind: TaskType, step: int) -> None:
        """Move a job up (-1) or down (+1) the list."""
        i = self.priority.index(kind)
        j = i + step
        if 0 <= j < len(self.priority):
            self.priority[i], self.priority[j] = self.priority[j], self.priority[i]

    def toggle(self, kind: TaskType) -> None:
        self.enabled ^= {kind}

    def work_speed(self, kind: TaskType) -> float:
        """How fast this fella does a job, compared to a beginner."""
        return ((1 + self.rules.speed_per_level * self.level(kind))
                * self.type.task_bonus.get(kind, 1.0))

    # Thinking and moving

    def tick(self, board: TaskBoard, paths: Pathfinder) -> Task | None:
        """Advance one step. Returns a job on the tick its work is finished."""
        self.last_x, self.last_y = self.x, self.y
        if self.task and (self.task.type not in self.enabled or not board.is_valid(
                self.task, self.carrying if self.fetched else None)):
            self.drop_task(board)

        if self.state is FellaState.IDLE:
            if self.rest:
                self.rest -= 1
            else:
                self.state = FellaState.CHOOSE_TASK
        elif self.state is FellaState.CHOOSE_TASK:
            self._choose(board, paths)
        elif self.state is FellaState.PATHFIND:
            self._plan(board, paths)
        elif self.state is FellaState.WALK:
            self._walk(paths)
        elif self.state is FellaState.WORK:
            self.work_left -= self.work_speed(self.task.type)
            if self.work_left <= 0:
                self.state = FellaState.DONE
                return self.task
        elif self.state is FellaState.DONE:
            self.state = FellaState.IDLE
        elif self.state in (FellaState.STROLL, FellaState.RELAX):
            self._enjoy(board, paths)
        return None

    def relax(self, what: str, ticks: int, path=(), seat: tuple | None = None,
              path_version: int = -1) -> None:
        """Start a break, walking somewhere first if there is a path."""
        self.leisure, self.leisure_left, self.seat = what, ticks, seat
        self.path, self.path_version = list(path), path_version
        self.bored = 0
        self.state = FellaState.STROLL if path else FellaState.RELAX

    def stop_leisure(self) -> None:
        if self.leisure:
            self.leisure, self.seat, self.path = "", None, []
            self.state, self.rest = FellaState.IDLE, 0

    def _enjoy(self, board: TaskBoard, paths: Pathfinder) -> None:
        """One tick of a break. Work always comes first."""
        self.leisure_left -= 1
        if self.leisure_left % REST_TICKS == 0:
            self._forget_unreachable(paths)
            if self._claim_nearest(board, self.enabled):
                self.leisure, self.seat = "", None
                return
        if self.leisure_left <= 0:
            self.stop_leisure()
        elif self.state is FellaState.STROLL:
            if self.path_version != paths.world.walk_version:
                self.stop_leisure()
            elif self._step():
                self.state = FellaState.RELAX

    def _forget_unreachable(self, paths: Pathfinder) -> None:
        if self.unreachable_version != paths.world.walk_version:
            self.unreachable.clear()
            self.unreachable_version = paths.world.walk_version

    def drop_task(self, board: TaskBoard) -> None:
        if self.task:
            board.release(self.task, self.id)
        self.task, self.path, self.fetched = None, [], False
        self.state, self.rest = FellaState.IDLE, 0

    def finish_task(self, board: TaskBoard) -> None:
        self.xp[self.task.type] += 1
        board.complete(self.task, self.id)
        self.task, self.fetched = None, False

    def bring_ingredients(self) -> None:
        """FEED, second half: walk from storage to the building."""
        self.fetched = True
        self.state = FellaState.PATHFIND

    def _choose(self, board: TaskBoard, paths: Pathfinder) -> None:
        """Take the nearest open job of the most important kind that has any."""
        self._forget_unreachable(paths)
        if self.carrying.total:
            # Fill up on more goods first, then bring everything to storage.
            gathering = {TaskType.HARVEST, TaskType.CARRY, TaskType.COLLECT}
            kinds = gathering if self.free_hands > 0 else set()
        else:
            kinds = self.enabled
        if self._claim_nearest(board, kinds & self.enabled):
            return
        if self.carrying.total and self._deliver_or_drop(paths):
            return
        self.state, self.rest = FellaState.IDLE, REST_TICKS

    def _claim_nearest(self, board: TaskBoard, kinds: set[TaskType]) -> bool:
        """Most important kind first, then the shortest way, then the board's order."""
        if not kinds:
            return False
        rank = {kind: i for i, kind in enumerate(self.priority) if kind in kinds}
        refused: set[Task] = set()             # jobs that are gone since the last scan
        claims, (x, y) = board.claims, self.cell
        while True:
            best, best_rank, best_way = None, len(rank) + len(self.priority), 0
            for task in board.tasks:
                its_rank = rank.get(task.type)
                if its_rank is not None and task.type is TaskType.FEED and board.is_urgent(task):
                    its_rank = -1
                if its_rank is None or its_rank > best_rank:
                    continue
                way = abs(task.x - x) + abs(task.y - y)
                if ((its_rank < best_rank or way < best_way) and (task.x, task.y) not in claims
                        and task not in self.unreachable and task not in refused):
                    best, best_rank, best_way = task, its_rank, way
            if best is None:
                return False
            if board.claim(best, self.id):
                self.task = best
                self.state = FellaState.PATHFIND
                return True
            refused.add(best)

    def _deliver_or_drop(self, paths: Pathfinder) -> bool:
        """Head for the nearest storage. Without one, or if not a carrier, put it all down."""
        world = paths.world
        if TaskType.CARRY in self.enabled:
            routes = []
            for storage in world.storages():
                path = paths.path(self.cell, *world.access_cells(storage))
                if path is not None:
                    routes.append((len(path), storage.x, storage.y))
            if routes:
                _, x, y = min(routes)
                # Not claimed on the board: any number of fellas can share a crate.
                self.task = Task(TaskType.CARRY, x, y, deliver=True)
                self.state = FellaState.PATHFIND
                return True
        spots = [self.cell, *((t.x, t.y) for t in world.neighbors(*self.cell))]
        spot = next((s for s in spots if world.is_walkable(*s)), None)
        if spot is None:
            return False
        world.drop(spot, self.carrying)
        return True                            # hands are free, so choose again next tick

    def _route(self, paths: Pathfinder) -> list[tuple[int, int]] | None:
        world, task = paths.world, self.task
        if task.type is TaskType.FEED and not self.fetched:
            cells = [cell for s in world.storages() for cell in world.access_cells(s)]
            return paths.path(self.cell, *cells)
        if task.deliver or task.type in (TaskType.FEED, TaskType.COLLECT):
            return paths.path(self.cell, *world.access_cells(world.building_at(*task.cell)))
        if task.type is TaskType.CARRY and not any(
                paths.path(task.cell, *world.access_cells(s)) is not None
                for s in world.storages()):
            return None                        # no point picking up what cannot be delivered
        return paths.path(self.cell, task.cell)

    def _plan(self, board: TaskBoard, paths: Pathfinder) -> None:
        path = self._route(paths)
        if path is None:
            self.unreachable.add(self.task)
            self.drop_task(board)
            self.state = FellaState.CHOOSE_TASK
            return
        self.path_version = paths.world.walk_version
        # If stopped between two tiles, step back onto the last one first.
        self.path = path if (self.x, self.y) == self.cell else [self.cell, *path]
        self.state = FellaState.WALK

    def _walk(self, paths: Pathfinder) -> None:
        if self.path_version != paths.world.walk_version:
            self.state = FellaState.PATHFIND
            return
        if self._step():
            self.work_left = self.rules.work_seconds[self.task.type] * TICK_RATE
            self.state = FellaState.WORK

    def _step(self) -> bool:
        """Move along the path for one tick. True once at the end of it."""
        budget = self.rules.walk_tiles_per_second * self.type.speed / TICK_RATE
        while self.path and budget > 0:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            distance = abs(dx) + abs(dy)       # always along a single axis
            if dx:
                self.facing = 1 if dx > 0 else -1
            if distance <= budget + 1e-9:
                self.x, self.y = float(tx), float(ty)
                self.cell = self.path.pop(0)
                self.walked += distance
                budget -= distance
            else:
                self.x += dx / distance * budget
                self.y += dy / distance * budget
                self.walked += budget
                budget = 0
        return not self.path
