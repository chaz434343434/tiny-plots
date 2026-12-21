"""Pan and zoom. World units are ground pixels; +y is toward the viewer."""

import math

from game.render.stack import TILT
from game.render.viewport import INTERNAL_SIZE

ZOOMS = (1, 2, 3, 4)
PAN_SPEED = 160            # internal pixels per second, the same at every zoom


def _snap(value: float) -> int:
    # Unlike round(), this never flips between neighbors at .5 positions.
    return math.floor(value + 0.5)


class Camera:
    def __init__(self, x: float = 0, y: float = 0, zoom: int = 1):
        self.x, self.y, self.zoom = x, y, zoom

    def world_to_screen(self, wx: float, wy: float) -> tuple[int, int]:
        """The camera and the point snap separately, so objects never jitter apart."""
        z = self.zoom
        return (_snap(wx * z) - _snap(self.x * z) + INTERNAL_SIZE[0] // 2,
                _snap(wy * z * TILT) - _snap(self.y * z * TILT) + INTERNAL_SIZE[1] // 2)

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        z = self.zoom
        return ((sx - INTERNAL_SIZE[0] // 2 + _snap(self.x * z)) / z,
                (sy - INTERNAL_SIZE[1] // 2 + _snap(self.y * z * TILT)) / (z * TILT))

    def pan(self, dx: float, dy: float) -> None:
        """Move the view by an amount in internal screen pixels."""
        self.x += dx / self.zoom
        self.y += dy / (self.zoom * TILT)

    def clamp(self, bounds: tuple[float, float]) -> None:
        """Keep the middle of the view inside a world of this size."""
        self.x = max(0, min(bounds[0], self.x))
        self.y = max(0, min(bounds[1], self.y))

    def step_zoom(self, steps: int, around: tuple[int, int] | None = None) -> None:
        """Zoom in or out, keeping the world point under `around` in place."""
        i = ZOOMS.index(self.zoom) + steps
        zoom = ZOOMS[max(0, min(len(ZOOMS) - 1, i))]
        if around is None:
            self.zoom = zoom
            return
        before = self.screen_to_world(*around)
        self.zoom = zoom
        after = self.screen_to_world(*around)
        self.x += before[0] - after[0]
        self.y += before[1] - after[1]
