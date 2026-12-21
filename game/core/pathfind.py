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
        self._areas: dict[Cell, int] = {}      # walkable cell -> number of its connected area
        self._areas_version = -1

    def path(self, start: Cell, *goals: Cell) -> list[Cell] | None:
        if self.version != self.world.walk_version or len(self._cache) >= MAX_CACHED:
            self.version = self.world.walk_version
            self._cache.clear()
        key = (start, *goals)
        if key not in self._cache:
            self._cache[key] = find_path(self.world, *key) if self._connected(start, goals) else None
        found = self._cache[key]
        return None if found is None else list(found)

    def _connected(self, start: Cell, goals: tuple[Cell, ...]) -> bool:
        """Whether there can be a way. Without this, a search for something fenced off
        would walk over the whole map before giving up."""
        if start in goals:
            return True
        areas = self._find_areas()
        # The start may be blocked, see find_path.
        near = {areas.get(cell) for cell in (start, *((t.x, t.y) for t in
                                                      self.world.neighbors(*start)))} - {None}
        return any(areas.get(goal) in near for goal in goals)

    def _find_areas(self) -> dict[Cell, int]:
        world = self.world
        if self._areas_version != world.walk_version:
            self._areas_version = world.walk_version
            walkable = {(t.x, t.y) for t in world.tiles if t.owned and t.occupant is None}
            self._areas, number = {}, 0
            while walkable:
                number += 1
                edge = [walkable.pop()]
                while edge:
                    x, y = cell = edge.pop()
                    self._areas[cell] = number
                    for step in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
                        if step in walkable:
                            walkable.remove(step)
                            edge.append(step)
        return self._areas
