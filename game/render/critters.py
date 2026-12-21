"""Small animals that only live on the screen: butterflies and bees by day, moths around the
lanterns and fireflies at night. Where each one is follows from the time alone, so there is
nothing to save. Which building draws which visitors is in data/ ("visitors")."""

import math

import pygame

from game.render.camera import Camera
from game.render.palette import BLUE, CREAM, INK, LEAF, ORANGE, PLUM, SKIN, STRAW, WOOD
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import TILE, WorldView

LOOK_EVERY = 1.0           # seconds between looks at what stands where
# (share of the day): start coming, all there, start leaving, all gone.
DAYTIME = (0.02, 0.06, 0.58, 0.63)
NIGHTTIME = (0.66, 0.70, 0.93, 0.97)
MOTHS, BEES, FIREFLIES = 3, 3, 2               # for each lantern, hive, or tree
WILD_BUTTERFLIES, WILD_FIREFLIES = 3, 6        # at most this many live in the grass
MOST = 40                  # of each kind
AWAY = 45                  # newcomers start this far away, in world units
WINGS = (PLUM[1], ORANGE, BLUE[2], CREAM, STRAW[2])
FIREFLY_HALO = (46, 44, 14)


def presence(share: float, hours: tuple[float, float, float, float]) -> float:
    """From 0, gone, to 1, all there."""
    come, there, leave, gone = hours
    return max(0.0, min(1.0, (share - come) / (there - come), (gone - share) / (gone - leave)))


def spread(spots: list, most: int) -> list:
    """Up to `most` of them, from all over the farm."""
    spots = sorted(spots)
    return [spots[(2 * i + 1) * len(spots) // (2 * most)] for i in range(most)
            ] if len(spots) > most else spots


class Critters:
    def __init__(self, view: WorldView):
        self.view = view
        self.looked_at = -LOOK_EVERY
        self.homes: dict[str, list[tuple[float, float, int]]] = {}     # x, y, number

    def _look(self) -> None:
        """Find a home for everyone."""
        view, world = self.view, self.view.world
        self.looked_at = view.seconds
        homes = {"butterflies": [], "bees": [], "moths": [], "fireflies": []}
        numbers = {"bees": BEES, "moths": MOTHS, "fireflies": FIREFLIES, "butterflies": 1}
        for building in world.buildings.values():
            kind = building.type
            x, y = (building.x + building.size[0] / 2) * TILE, (building.y + building.size[1] / 2) * TILE
            seed = building.x * 31 + building.y * 17
            for visitor in ([kind.visitors] if kind.visitors else []) + ["moths"] * (kind.glow > 0):
                homes[visitor] += [(x, y, seed + 7 * i) for i in range(numbers[visitor])]
        flowers, grass = [], []
        for (tx, ty), (looks, dx, dy) in view.tufts.items():
            tile = world.get(tx, ty)
            if not tile.owned or tile.occupant or tile.ground_type != "grass":
                continue
            home = tx * TILE + dx, ty * TILE + dy, tx * 31 + ty * 17
            (flowers if looks in view.flowers else grass).append(home)
        homes["butterflies"] += spread(flowers, WILD_BUTTERFLIES)
        homes["fireflies"] += spread(grass, WILD_FIREFLIES)
        self.homes = {kind: spots[:MOST] for kind, spots in homes.items()}

    def _spots(self, camera: Camera, kind: str, there: float):
        """(screen x, screen y, time, number) of everyone of this kind who is in sight."""
        if self.view.seconds - self.looked_at >= LOOK_EVERY or not self.homes:
            self._look()
        zoom = camera.zoom
        for x, y, seed in self.homes[kind]:
            t = self.view.seconds + seed * 1.7
            dx, dy, z = PATHS[kind](t, seed)
            far = (1 - there) * AWAY
            # Around the home as seen on the screen, so nobody hides behind it for long.
            sx, sy = camera.world_to_screen(x, y)
            sx += round((dx + far * math.cos(seed)) * zoom)
            sy += round((dy - z - far) * zoom)
            if 0 <= sx < INTERNAL_SIZE[0] and 0 <= sy < INTERNAL_SIZE[1]:
                yield sx, sy, t, seed

    def draw(self, surface: pygame.Surface, camera: Camera, share: float) -> None:
        """Whoever is lit by the sun or a lantern. Call this before the night falls."""
        if self.view.still:
            return
        z = camera.zoom
        there = presence(share, DAYTIME)
        if there:
            for x, y, t, seed in self._spots(camera, "butterflies", there):
                color = WINGS[seed % len(WINGS)]
                surface.fill(WOOD[0], (x, y, z, z))
                if t * 5 % 1 < 0.5:                            # wings up, or spread
                    surface.fill(color, (x - z, y - z, z, 2 * z))
                    surface.fill(color, (x + z, y - z, z, 2 * z))
                else:
                    surface.fill(color, (x, y - 2 * z, z, 2 * z))
            for x, y, t, _ in self._spots(camera, "bees", there):
                surface.fill(INK, (x, y, z, z))
                surface.fill(STRAW[2], (x + z, y, z, z))
                if t * 11 % 1 < 0.5:
                    surface.fill(CREAM, (x, y - z, z, z))
        there = presence(share, NIGHTTIME)
        if there:
            for x, y, t, _ in self._spots(camera, "moths", there):
                surface.fill(SKIN[0], (x, y, z, z))
                if t * 8 % 1 < 0.6:
                    surface.fill(CREAM, (x - z, y - z, z, z))
                    surface.fill(CREAM, (x + z, y - z, z, z))
                else:
                    surface.fill(CREAM, (x - z, y, 3 * z, z))

    def draw_glowing(self, surface: pygame.Surface, camera: Camera, share: float) -> None:
        """Fireflies shine by themselves. Call this after the night fell."""
        there = presence(share, NIGHTTIME)
        if self.view.still or not there:
            return
        z = camera.zoom
        for x, y, t, seed in self._spots(camera, "fireflies", there):
            shine = math.sin(t * 1.3)
            if shine < 0:
                continue
            surface.fill(FIREFLY_HALO, (x - z, y, 3 * z, z), pygame.BLEND_RGB_ADD)
            surface.fill(FIREFLY_HALO, (x, y - z, z, 3 * z), pygame.BLEND_RGB_ADD)
            surface.fill(STRAW[2] if shine > 0.4 else LEAF[3], (x, y, z, z))


# Paths: right, down and up from home, in unzoomed pixels, at a time.

def _flutter(t: float, seed: int) -> tuple[float, float, float]:
    """A butterfly sits on its flower for a while, then goes for a round."""
    out = max(0.0, min(1.0, 0.6 + 1.5 * math.sin(t * 0.37)))
    out = out * out * (3 - 2 * out)
    return (out * (17 * math.sin(t * 0.71) + 8 * math.sin(t * 1.9)),
            out * (10 * math.sin(t * 0.53 + 1) + 4 * math.sin(t * 1.3)),
            7 + out * (8 + 3 * math.sin(t * 4.1)))


def _circle_light(t: float, seed: int) -> tuple[float, float, float]:
    """A moth keeps bumping toward the lantern, which hangs 14 pixels up."""
    turn = t * (2.1 + seed % 5 * 0.35) * (1 if seed % 2 else -1) + 0.6 * math.sin(t * 5.3)
    reach = 7 + 3.5 * math.sin(t * 1.7) + 1.5 * math.sin(t * 6.1)
    return reach * math.cos(turn), 0.5 * reach * math.sin(turn), 14 + 3 * math.sin(t * 2.9)


def _buzz(t: float, seed: int) -> tuple[float, float, float]:
    turn = t * (1.3 + seed % 3 * 0.4)
    reach = 9 + 5 * math.sin(t * 0.8)
    return (reach * math.cos(turn) + math.sin(t * 9), 0.5 * reach * math.sin(turn),
            9 + 4 * math.sin(t * 1.9))


def _drift(t: float, seed: int) -> tuple[float, float, float]:
    return (13 * math.sin(t * 0.23) + 4 * math.sin(t * 0.9), 6 * math.sin(t * 0.31 + 2),
            8 + 4 * math.sin(t * 0.47))


PATHS = {"butterflies": _flutter, "bees": _buzz, "moths": _circle_light, "fireflies": _drift}
