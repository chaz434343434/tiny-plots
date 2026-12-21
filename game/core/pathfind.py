"""A* over walkable tiles, moving in four directions, with a path cache."""

from heapq import heappop, heappush

from game.core.world import World

Cell = tuple[int, int]
MAX_CACHED = 4096


def find_path(world: World, start: Cell, *goals: Cell) -> list[Cell] | None:
    """Cells to step on after `start` to reach the nearest goal, or None if there is no way.

    The start itself may be blocked, so a fella caught under a new building can leave.
    """
    if start in goals:
        return []
    goals = [goal for goal in goals if world.is_walkable(*goal)]
    if not goals:
        return None
    came_from: dict[Cell, Cell | None] = {start: None}
    cost = {start: 0}
    order = 0                  # keeps ties in a fixed order
    frontier = [(0, 0, start)]
    while frontier:
        _, _, cell = heappop(frontier)
        if cell in goals:
            path = []
            while cell != start:
                path.append(cell)
                cell = came_from[cell]
            return path[::-1]
        for tile in world.neighbors(*cell):
            step = (tile.x, tile.y)
            new_cost = cost[cell] + 1
            if world.is_walkable(*step) and new_cost < cost.get(step, 1 << 30):
                cost[step] = new_cost
                came_from[step] = cell
                order += 1
                guess = min(abs(step[0] - gx) + abs(step[1] - gy) for gx, gy in goals)
                heappush(frontier, (new_cost + guess, order, step))
    return None


class Pathfinder:
    """Remembers paths until the world's walkable tiles change."""

    def __init__(self, world: World):
        self.world = world
        self.version = world.walk_version
        self._cache: dict[tuple[Cell, ...], list[Cell] | None] = {}

    def path(self, start: Cell, *goals: Cell) -> list[Cell] | None:
        if self.version != self.world.walk_version or len(self._cache) >= MAX_CACHED:
            self.version = self.world.walk_version
            self._cache.clear()
        key = (start, *goals)
        if key not in self._cache:
            self._cache[key] = find_path(self.world, *key)
        found = self._cache[key]
        return None if found is None else list(found)
