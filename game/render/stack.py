"""Sprite stacks: flat slices piled up to look 3D, baked once per angle."""

import json
import math
from pathlib import Path

import pygame

ASSETS = Path(__file__).resolve().parents[2] / "assets"
STACKS_DIR = ASSETS / "stacks"
ANGLE_STEPS = 32           # baked views per full turn (11.25 degrees each)
TILT = 0.75                # camera tilt: how much ground depth is squashed
_UP = 4                    # slices are enlarged before rotating, for cleaner edges


def angle_index(angle: float) -> int:
    """Snap an angle in degrees to the nearest baked step."""
    return round(angle * ANGLE_STEPS / 360) % ANGLE_STEPS


class StackSprite:
    hits = 0               # cache statistics, shared by all sprites
    misses = 0

    def __init__(self, slices: list[pygame.Surface], layer_height: int = 1, pivot=None):
        if not slices:
            raise ValueError("a stack needs at least one slice")
        if len({s.get_size() for s in slices}) != 1:
            raise ValueError("all slices in a stack must be the same size")
        self.slices = slices
        self.layer_height = layer_height
        w, h = slices[0].get_size()
        self.pivot = tuple(pivot) if pivot else (w / 2, h / 2)
        self._cache: dict[tuple, tuple[pygame.Surface, int, int]] = {}

    @classmethod
    def load(cls, name: str, stacks_dir: Path = STACKS_DIR) -> "StackSprite":
        folder = stacks_dir / name
        paths = sorted(folder.glob(f"{name}_[0-9][0-9].png"))
        if not paths:
            raise FileNotFoundError(f"no slices in {folder} (run tools/gen_stacks.py)")
        info_path = folder / f"{name}.json"
        info = json.loads(info_path.read_text()) if info_path.exists() else {}
        return cls([pygame.image.load(p) for p in paths],
                   info.get("layer_height", 1), info.get("pivot"))

    def tinted(self, color) -> "StackSprite":
        """A copy with every slice multiplied by a color (alpha is kept)."""
        slices = [piece.copy() for piece in self.slices]
        for piece in slices:
            piece.fill(color, special_flags=pygame.BLEND_RGB_MULT)
        return StackSprite(slices, self.layer_height, self.pivot)

    def bake(self, angle: float = 0, zoom: int = 1, lean: int = 0,
             flip: bool = False) -> tuple[pygame.Surface, int, int]:
        """Return (image, pivot_x, pivot_y) for this view, building it on first use.

        `lean` shifts slices sideways, from 0 px at the bottom to `lean` px at the top.
        `flip` mirrors the sprite left to right (before leaning).
        """
        key = (angle_index(angle), zoom, lean, flip)
        baked = self._cache.get(key)
        if baked is not None:
            StackSprite.hits += 1
            return baked
        StackSprite.misses += 1
        if zoom == 1:
            baked = self._composite(key[0] * 360 / ANGLE_STEPS, lean, flip)
        else:
            image, px, py = self.bake(angle, 1, lean, flip)
            baked = pygame.transform.scale_by(image, zoom), px * zoom, py * zoom
        self._cache[key] = baked
        return baked

    def _composite(self, degrees: float, lean: int = 0,
                   flip: bool = False) -> tuple[pygame.Surface, int, int]:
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
        big = pygame.Surface((side * _UP, side * _UP), pygame.SRCALPHA)
        center = (side * _UP // 2, side * _UP // 2)
        for i, piece in enumerate(self.slices):
            turned = pygame.transform.rotate(pygame.transform.scale_by(piece, _UP), degrees)
            big.fill((0, 0, 0, 0))
            big.blit(turned, turned.get_rect(center=center))
            layer = pygame.transform.scale(big, (side, flat))
            if flip:
                layer = pygame.transform.flip(layer, True, False)
            shift = round(lean * i / max(1, len(self.slices) - 1))
            canvas.blit(layer, (margin + shift, rise - i * self.layer_height))

        offset = pygame.Vector2(self.pivot[0] - w / 2, self.pivot[1] - h / 2).rotate(-degrees)
        px = margin + round(side / 2 + (-offset.x if flip else offset.x))
        py = round(rise + flat / 2 + offset.y * TILT)
        crop = canvas.get_bounding_rect()
        return canvas.subsurface(crop).copy(), px - crop.x, py - crop.y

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
             flip: bool = False) -> tuple[pygame.Surface, int, int]:
        """Icons always face the viewer, so only the zoom matters."""
        if zoom not in self._cache:
            w, h = self.image.get_size()
            self._cache[zoom] = (pygame.transform.scale_by(self.image, zoom),
                                 w * zoom // 2, (h + self.lift) * zoom)
        return self._cache[zoom]
