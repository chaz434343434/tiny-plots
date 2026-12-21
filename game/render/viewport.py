"""Scales the low-res internal surface to the window: whole numbers only."""

import pygame

INTERNAL_SIZE = (480, 270)


def fit(window_size: tuple[int, int]) -> tuple[int, pygame.Rect]:
    """Return the largest integer scale that fits and the centered output rect."""
    iw, ih = INTERNAL_SIZE
    ww, wh = window_size
    scale = max(1, min(ww // iw, wh // ih))
    w, h = iw * scale, ih * scale
    return scale, pygame.Rect((ww - w) // 2, (wh - h) // 2, w, h)


def window_to_internal(pos: tuple[int, int], window_size: tuple[int, int]):
    """Turn a window position into an internal pixel, or None on the borders."""
    scale, rect = fit(window_size)
    if not rect.collidepoint(pos):
        return None
    return (pos[0] - rect.x) // scale, (pos[1] - rect.y) // scale


def present(internal: pygame.Surface, target: pygame.Surface, bar_color) -> None:
    """Draw the internal surface on the window with nearest-neighbor scaling."""
    scale, rect = fit(target.get_size())
    target.fill(bar_color)
    target.blit(pygame.transform.scale_by(internal, scale), rect)
