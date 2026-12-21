"""Sprite stacks: flat slices piled up to look 3D, baked once per angle."""

import json
import math
from functools import lru_cache
from pathlib import Path

import pygame

from game.core.paths import resource_path
from game.render.palette import INK

ASSETS = resource_path("assets")
STACKS_DIR = ASSETS / "stacks"
ANGLE_STEPS = 32           # baked views per full turn (11.25 degrees each)
TILT = 0.75                # camera tilt: how much ground depth is squashed
WAVES = 8                  # frames of a drifting slice
SHADOW_ALPHA = 52
_UP = 4                    # slices are enlarged before rotating, for cleaner edges


@lru_cache(maxsize=1024)
def angle_index(angle: float) -> int:
    """Snap an angle in degrees to the nearest baked step."""
    return round(angle * ANGLE_STEPS / 360) % ANGLE_STEPS


class StackSprite:
    hits = 0               # cache statistics, shared by all sprites
    misses = 0

    def __init__(self, slices: list[pygame.Surface], layer_height: int = 1, pivot=None,
                 ripple=()):
        if not slices:
            raise ValueError("a stack needs at least one slice")
        if len({s.get_size() for s in slices}) != 1:
            raise ValueError("all slices in a stack must be the same size")
        self.slices = slices
        self.layer_height = layer_height
        w, h = slices[0].get_size()
        self.pivot = tuple(pivot) if pivot else (w / 2, h / 2)
        self.ripple = frozenset(ripple)        # slices that drift around, like glints on water
        self.bleed = 0         # extra pixels per edge when turned, so ground has no gaps
        self._cache: dict[tuple, tuple[pygame.Surface, int, int]] = {}
        self._layers: tuple[float, list] = (-1, [])    # turned slices of the latest angle
        self._shadows: dict[tuple[float, float], StackSprite] = {}
        self._turned: dict[int, StackSprite] = {}

    @classmethod
    def load(cls, name: str, stacks_dir: Path = STACKS_DIR) -> "StackSprite":
        folder = stacks_dir / name
        paths = sorted(folder.glob(f"{name}_[0-9][0-9].png"))
        if not paths:
            raise FileNotFoundError(f"no slices in {folder} (run tools/gen_stacks.py)")
        info_path = folder / f"{name}.json"
        info = json.loads(info_path.read_text()) if info_path.exists() else {}
        return cls([pygame.image.load(p) for p in paths],
                   info.get("layer_height", 1), info.get("pivot"), info.get("ripple", ()))

    def tinted(self, color) -> "StackSprite":
        """A copy with every slice multiplied by a color (alpha is kept)."""
        slices = [piece.copy() for piece in self.slices]
        for piece in slices:
            piece.fill(color, special_flags=pygame.BLEND_RGB_MULT)
        copy = StackSprite(slices, self.layer_height, self.pivot, self.ripple)
        copy.bleed = self.bleed
        return copy

    def turned(self, turns: int) -> "StackSprite":
        """This stack after some clockwise quarter turns. No detail is lost by that."""
        turns %= 4
        if not turns:
            return self
        if turns not in self._turned:
            w, h = self.slices[0].get_size()
            x, y = self.pivot
            for _ in range(turns):
                x, y, w, h = h - y, x, h, w
            copy = StackSprite([pygame.transform.rotate(piece, -90 * turns)
                                for piece in self.slices], self.layer_height, (x, y), self.ripple)
            copy.bleed = self.bleed
            self._turned[turns] = copy
        return self._turned[turns]

    def shadow(self, shear: tuple[float, float]) -> "StackSprite":
        """What this stack casts on the ground: every slice, moved by `shear` per pixel up."""
        if shear not in self._shadows:
            dx, dy = shear
            w, h = self.slices[0].get_size()
            reach = math.ceil(max(abs(dx), abs(dy)) * len(self.slices) / 4) * 4
            shape = pygame.Mask((w + 2 * reach, h + 2 * reach))
            for i, piece in enumerate(self.slices):
                rise = i * self.layer_height
                shape.draw(pygame.mask.from_surface(piece),
                           (reach + round(dx * rise), reach + round(dy * rise)))
            flat = shape.to_surface(setcolor=(*INK, SHADOW_ALPHA), unsetcolor=(0, 0, 0, 0))
            self._shadows[shear] = StackSprite(
                [flat], pivot=(self.pivot[0] + reach, self.pivot[1] + reach))
        return self._shadows[shear]

    def bake(self, angle: float = 0, zoom: int = 1, lean: int = 0,
             flip: bool = False, wave: int = 0) -> tuple[pygame.Surface, int, int]:
        """Return (image, pivot_x, pivot_y) for this view, building it on first use.

        `lean` shifts slices sideways, from 0 px at the bottom to `lean` px at the top.
        `flip` mirrors the sprite left to right (before leaning).
        `wave` (0 to WAVES - 1) is the phase of the drifting slices.
        """
        key = (angle_index(angle), zoom, lean, flip, wave if self.ripple else 0)
        baked = self._cache.get(key)
        if baked is not None:
            StackSprite.hits += 1
            return baked
        StackSprite.misses += 1
        if zoom == 1:
            baked = self._composite(key[0] * 360 / ANGLE_STEPS, lean, flip, key[4])
        else:
            image, px, py = self.bake(angle, 1, lean, flip, wave)
            baked = pygame.transform.scale_by(image, zoom), px * zoom, py * zoom
        self._cache[key] = baked
        return baked

    def _composite(self, degrees: float, lean: int = 0,
                   flip: bool = False, wave: int = 0) -> tuple[pygame.Surface, int, int]:
        w, h = self.slices[0].get_size()
        # Room for any rotation. Growing in steps of 8 adds 4 px per edge, which the
        # tilt turns into exactly 3, so unrotated art stays on whole pixels.
        side = max(w, h)
        while side < math.hypot(w, h):
            side += 8
        flat = round(side * TILT)
        rise = (len(self.slices) - 1) * self.layer_height
        margin = abs(lean)
        canvas = pygame.Surface((side + 2 * margin, flat + rise), pygame.SRCALPHA)
        if self._layers[0] != degrees:         # leaning and drifting reuse these
            self._layers = degrees, self._turned_slices(degrees, side, flat)
        for i, layer in self._layers[1]:
            if flip:
                layer = pygame.transform.flip(layer, True, False)
            shift = round(lean * i / max(1, len(self.slices) - 1))
            up = i * self.layer_height
            if i in self.ripple:
                turn = wave / WAVES * math.tau
                shift += round(1.4 * math.cos(turn))
                up += round(math.sin(turn))
            canvas.blit(layer, (margin + shift, rise - up))

        offset = pygame.Vector2(self.pivot[0] - w / 2, self.pivot[1] - h / 2).rotate(-degrees)
        px = margin + round(side / 2 + (-offset.x if flip else offset.x))
        py = round(rise + flat / 2 + offset.y * TILT)
        crop = canvas.get_bounding_rect()
        return canvas.subsurface(crop).copy(), px - crop.x, py - crop.y

    def _turned_slices(self, degrees: float, side: int, flat: int) -> list:
        """(slice number, image) of every slice that is not empty, turned and tilted."""
        w, h = self.slices[0].get_size()
        big = pygame.Surface((side * _UP, side * _UP), pygame.SRCALPHA)
        extra = 2 * self.bleed if degrees % 90 else 0
        layers = []
        for i, piece in enumerate(self.slices):
            if not piece.get_bounding_rect():
                continue
            if degrees % 90:
                grown = pygame.transform.scale(piece, ((w + extra) * _UP, (h + extra) * _UP))
                turned = pygame.transform.rotate(grown, degrees)
                turned.set_alpha(None)         # plain copy, much faster than blending
                big.fill((0, 0, 0, 0))
                big.blit(turned, turned.get_rect(center=big.get_rect().center))
                layers.append((i, pygame.transform.scale(big, (side, flat))))
            else:                              # square on: no need to enlarge
                turned = pygame.transform.rotate(piece, degrees)
                small = pygame.Surface((side, side), pygame.SRCALPHA)
                small.blit(turned, turned.get_rect(center=(side // 2, side // 2)))
                layers.append((i, pygame.transform.scale(small, (side, flat))))
        return layers

    def draw(self, surface: pygame.Surface, x: float, y: float, angle: float = 0,
             zoom: int = 1) -> None:
        image, px, py = self.bake(angle, zoom)
        surface.blit(image, (round(x) - px, round(y) - py))


class IconSprite:
    """A flat upright picture floating above a spot, drawn by the same renderer."""

    def __init__(self, image: pygame.Surface, lift: int = 0):
        self.image, self.lift = image, lift
        self._cache: dict[int, tuple[pygame.Surface, int, int]] = {}

    @classmethod
    def load(cls, name: str, lift: int = 0) -> "IconSprite":
        return cls(pygame.image.load(ASSETS / "ui" / f"{name}.png"), lift)

    def bake(self, angle: float = 0, zoom: int = 1, lean: int = 0,
             flip: bool = False, wave: int = 0) -> tuple[pygame.Surface, int, int]:
        """Icons always face the viewer, so only the zoom matters."""
        if zoom not in self._cache:
            w, h = self.image.get_size()
            self._cache[zoom] = (pygame.transform.scale_by(self.image, zoom),
                                 w * zoom // 2, (h + self.lift) * zoom)
        return self._cache[zoom]
