"""Pan and zoom. World units are ground pixels; +y is toward the viewer."""

import math

from game.render.stack import ANGLE_STEPS, TILT
from game.render.viewport import INTERNAL_SIZE

ZOOMS = (1, 2, 3, 4)
PAN_SPEED = 160            # internal pixels per second, the same at every zoom


def _snap(value: float) -> int:
    # Unlike round(), this never flips between neighbors at .5 positions.
    return math.floor(value + 0.5)


class Camera:
    def __init__(self, x: float = 0, y: float = 0, zoom: int = 1):
        self.x, self.y, self.zoom = x, y, zoom
        self.turn = 0                          # in baked angle steps, counterclockwise
        self._cos, self._sin = 1.0, 0.0

    @property
    def degrees(self) -> float:
        return self.turn * 360 / ANGLE_STEPS

    def rotate(self, steps: int) -> None:
        """Turn around the middle of the view."""
        self.turn = (self.turn + steps) % ANGLE_STEPS
        turn = math.radians(self.degrees)
        self._cos, self._sin = math.cos(turn), math.sin(turn)
        if self.turn % (ANGLE_STEPS // 4) == 0:                # keep quarter turns exact
            self._cos, self._sin = float(round(self._cos)), float(round(self._sin))

    def to_view(self, x: float, y: float) -> tuple[float, float]:
        """World to view axes: +x is right on the screen, +y toward the viewer."""
        return x * self._cos + y * self._sin, y * self._cos - x * self._sin

    def from_view(self, x: float, y: float) -> tuple[float, float]:
        return x * self._cos - y * self._sin, y * self._cos + x * self._sin

    def world_to_screen(self, wx: float, wy: float) -> tuple[int, int]:
        """The camera and the point snap separately, so objects never jitter apart."""
        return self.view_to_screen(*self.to_view(wx, wy))

    def view_to_screen(self, vx: float, vy: float) -> tuple[int, int]:
        z = self.zoom
        cx, cy = self.to_view(self.x, self.y)
        return (_snap(vx * z) - _snap(cx * z) + INTERNAL_SIZE[0] // 2,
                _snap(vy * z * TILT) - _snap(cy * z * TILT) + INTERNAL_SIZE[1] // 2)

    def screen_to_world(self, sx: float, sy: float) -> tuple[float, float]:
        z = self.zoom
        cx, cy = self.to_view(self.x, self.y)
        return self.from_view((sx - INTERNAL_SIZE[0] // 2 + _snap(cx * z)) / z,
                              (sy - INTERNAL_SIZE[1] // 2 + _snap(cy * z * TILT)) / (z * TILT))

    def pan(self, dx: float, dy: float) -> None:
        """Move the view by an amount in internal screen pixels."""
        wx, wy = self.from_view(dx / self.zoom, dy / (self.zoom * TILT))
        self.x += wx
        self.y += wy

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
