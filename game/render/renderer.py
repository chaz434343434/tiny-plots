"""Collects what to draw each frame and paints it back to front."""

import math
from operator import itemgetter

import pygame

from game.render.camera import Camera
from game.render.stack import TILT, IconSprite, StackSprite

# Flat ground, shadows on it, markers, then standing things.
GROUND, SHADOWS, MARKS, OBJECTS = range(4)

_depth = itemgetter(0, 1, 2)


class Renderer:
    def __init__(self, camera: Camera):
        self.camera = camera
        self.queue: list[tuple] = []
        self.drawn = 0

    def add(self, sprite: StackSprite | IconSprite, x: float, y: float, angle: float = 0,
            layer: int = OBJECTS, lean: int = 0, flip: bool = False, lift: int = 0,
            near: float = 0, wave: int = 0) -> None:
        """Queue a sprite. `lift` raises it that many unzoomed pixels off the ground.
        `near` sorts it as if it stood that much closer to the viewer. The camera turns
        everything; pass angle=-camera.degrees for things that always face the viewer."""
        vx, vy = self.camera.to_view(x, y)
        self.queue.append((layer, vy + near, vx, vy, sprite, angle, lean, flip, lift, wave))

    def flush(self, surface: pygame.Surface) -> None:
        """Draw everything queued, farthest first, and empty the queue."""
        self.queue.sort(key=_depth)
        zoom, turned = self.camera.zoom, self.camera.degrees
        # The same math as Camera.view_to_screen, with the camera's part worked out once.
        ox, oy = self.camera.view_to_screen(0, 0)
        zy, floor = zoom * TILT, math.floor
        width, height = surface.get_size()
        blits = []
        for _, _, x, y, sprite, angle, lean, flip, lift, wave in self.queue:
            image, px, py = sprite.bake(angle + turned, zoom, lean, flip, wave)
            left = floor(x * zoom + 0.5) + ox - px
            top = floor(y * zy + 0.5) + oy - py - lift * zoom
            if (left < width and top < height
                    and left + image.get_width() > 0 and top + image.get_height() > 0):
                blits.append((image, (left, top)))
        surface.fblits(blits)
        self.drawn = len(blits)
        self.queue.clear()
