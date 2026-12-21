"""Collects what to draw each frame and paints it back to front."""

from operator import itemgetter

import pygame

from game.render.camera import Camera
from game.render.stack import IconSprite, StackSprite

GROUND, MARKS, OBJECTS = range(3)     # flat ground, then markers on it, then standing things

_depth = itemgetter(0, 1, 2)


class Renderer:
    def __init__(self, camera: Camera):
        self.camera = camera
        self.queue: list[tuple] = []
        self.drawn = 0

    def add(self, sprite: StackSprite | IconSprite, x: float, y: float, angle: float = 0,
            layer: int = OBJECTS, lean: int = 0, flip: bool = False, lift: int = 0) -> None:
        """Queue a sprite. `lift` raises it that many unzoomed pixels off the ground."""
        self.queue.append((layer, y, x, sprite, angle, lean, flip, lift))

    def flush(self, surface: pygame.Surface) -> None:
        """Draw everything queued, farthest first, and empty the queue."""
        self.queue.sort(key=_depth)
        zoom, to_screen = self.camera.zoom, self.camera.world_to_screen
        width, height = surface.get_size()
        blits = []
        for _, y, x, sprite, angle, lean, flip, lift in self.queue:
            image, px, py = sprite.bake(angle, zoom, lean, flip)
            sx, sy = to_screen(x, y)
            left, top = sx - px, sy - py - lift * zoom
            if (left < width and top < height
                    and left + image.get_width() > 0 and top + image.get_height() > 0):
                blits.append((image, (left, top)))
        surface.fblits(blits)
        self.drawn = len(blits)
        self.queue.clear()
