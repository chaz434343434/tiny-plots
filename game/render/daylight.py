"""Time of day: the sun's position for shadows, and the night tint with lamp light."""

import pygame

from game.render.palette import DAWN, DUSK, LAMP, NIGHT, TWILIGHT
from game.render.stack import TILT

DAY_SECONDS = 600          # one full day
START = 0.08               # a new farm begins on a clear morning
SUNSET = 0.70              # share of the day when shadows end
SUN_STEPS = 9
WHITE = (255, 255, 255)

# (share of the day, color everything is multiplied by); blended in between.
SKY = ((0.0, DAWN), (0.06, WHITE), (0.54, WHITE), (0.64, DUSK), (0.73, TWILIGHT),
       (0.79, NIGHT), (0.92, NIGHT), (1.0, DAWN))


def day_share(seconds: float) -> float:
    """0 is sunrise; 1 is the next one."""
    return (START + seconds / DAY_SECONDS) % 1


def sky_color(share: float) -> tuple[int, int, int]:
    for (a, before), (b, after) in zip(SKY, SKY[1:]):
        if share <= b:
            t = (share - a) / (b - a)
            return tuple(round(p + (q - p) * t) for p, q in zip(before, after))
    return SKY[-1][1]


def sun_shear(share: float) -> tuple[float, float] | None:
    """How far a shadow moves (east, north) per pixel of height; None at night."""
    if share >= SUNSET:
        return None
    step = min(SUN_STEPS - 1, int(share / SUNSET * SUN_STEPS))
    side = step / (SUN_STEPS - 1) * 2 - 1      # -1 sunrise, 0 noon, 1 sunset
    return round(0.75 * side, 2), -0.25


class NightLight:
    """Darkens the finished world image, except around lamps."""

    def __init__(self, size: tuple[int, int]):
        self.light = pygame.Surface(size)
        self._glows: dict[int, pygame.Surface] = {}

    def _glow(self, radius: int) -> pygame.Surface:
        if radius not in self._glows:
            image = pygame.Surface((2 * radius, round(2 * radius * TILT)))
            for color, share in zip(LAMP, (1, 0.72, 0.42)):    # rings, to stay pixel-arty
                ring = image.get_rect().scale_by(share)
                pygame.draw.ellipse(image, color, ring)
            self._glows[radius] = image
        return self._glows[radius]

    def apply(self, surface: pygame.Surface, share: float,
              lamps: list[tuple[int, int, int]]) -> None:
        """`lamps` holds (screen x, screen y, radius in pixels)."""
        color = sky_color(share)
        if color == WHITE:
            return
        self.light.fill(color)
        if sum(color) < sum(DUSK):             # lamps go on when it gets dark
            for x, y, radius in lamps:
                glow = self._glow(radius)
                self.light.blit(glow, glow.get_rect(center=(x, y)),
                                special_flags=pygame.BLEND_RGB_MAX)
        surface.blit(self.light, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
