"""A* over walkable tiles, moving in four directions, with a path cache."""

from heapq import heappop, heappush

from game.core.world import World

Cell = tuple[int, int]
MAX_CACHED = 4096


def find_path(world: World, start: Cell, goal: Cell) -> list[Cell] | None:
    """Cells to step on after `start`, ending at `goal`, or None if unreachable.

    The start itself may be blocked, so a fella caught under a new building can leave.
    """
    if start == goal:
        return []
    if not world.is_walkable(*goal):
        return None
    came_from: dict[Cell, Cell | None] = {start: None}
    cost = {start: 0}
    order = 0                  # keeps ties in a fixed order
    frontier = [(0, 0, start)]
    while frontier:
        _, _, cell = heappop(frontier)
        if cell == goal:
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
                guess = abs(step[0] - goal[0]) + abs(step[1] - goal[1])
                heappush(frontier, (new_cost + guess, order, step))
    return None


class Pathfinder:
    """Remembers paths until the world's walkable tiles change."""

    def __init__(self, world: World):
        self.world = world
        self.version = world.walk_version
        self._cache: dict[tuple[Cell, Cell], list[Cell] | None] = {}

    def path(self, start: Cell, goal: Cell) -> list[Cell] | None:
        if self.version != self.world.walk_version or len(self._cache) >= MAX_CACHED:
            self.version = self.world.walk_version
            self._cache.clear()
        key = (start, goal)
        if key not in self._cache:
            self._cache[key] = find_path(self.world, start, goal)
        found = self._cache[key]
        return None if found is None else list(found)
