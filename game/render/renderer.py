"""Collects what to draw each frame and paints it back to front."""

import math
from operator import itemgetter

import pygame

from game.render.camera import Camera
from game.render.cutout import Cutout
from game.render.stack import TILT, IconSprite, StackSprite

# Flat ground, shadows on it, markers, then standing things.
GROUND, SHADOWS, MARKS, OBJECTS = range(4)

_depth = itemgetter(0, 1, 2)


class Renderer:
    def __init__(self, camera: Camera):
        self.camera = camera
        self.queue: list[tuple] = []
        # From Scene, in absolute pixels: the ground picture with its place, and ready images.
        self.backdrop: tuple[pygame.Surface, int, int] | None = None
        self.still: list[tuple] = []
        self.drawn = 0
        self.cutout: Cutout | None = None      # set when nothing may fall beside the land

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
        zoom, turned = self.camera.zoom, self.camera.degrees
        # The same math as Camera.view_to_screen, with the camera's part worked out once.
        ox, oy = self.camera.view_to_screen(0, 0)
        zy, floor = zoom * TILT, math.floor
        entries = self.still.copy()
        for layer, depth, x, y, sprite, angle, lean, flip, lift, wave in self.queue:
            image, px, py = sprite.bake(angle + turned, zoom, lean, flip, wave)
            left = floor(x * zoom + 0.5) - px
            top = floor(y * zy + 0.5) - py - lift * zoom
            entries.append((layer, depth, x, image, left, top,
                            left + image.get_width(), top + image.get_height()))
        entries.sort(key=_depth)
        if self.backdrop:
            image, left, top = self.backdrop
            surface.blit(image, (left + ox, top + oy))
        if self.cutout:                        # shadows end where the land ends
            split = next((i for i, e in enumerate(entries) if e[0] > SHADOWS), len(entries))
            self.cutout.take(surface)
            surface.fblits([(e[3], (e[4] + ox, e[5] + oy)) for e in entries[:split]])
            self.cutout.restore(surface)
            entries = entries[split:]
        x0, y0 = -ox, -oy
        x1, y1 = x0 + surface.get_width(), y0 + surface.get_height()
        blits = [(image, (left + ox, top + oy))
                 for _, _, _, image, left, top, right, bottom in entries
                 if left < x1 and right > x0 and top < y1 and bottom > y0]
        surface.fblits(blits)
        self.drawn = len(blits)
        self.queue.clear()
        self.backdrop, self.still = None, []
