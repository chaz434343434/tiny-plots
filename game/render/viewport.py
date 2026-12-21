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
    if rect.size != target.get_size():
        target.fill(bar_color)
    try:                                       # straight into the window saves a big copy
        pygame.transform.scale_by(internal, scale, target.subsurface(rect))
    except ValueError:                         # another pixel format, or a tiny window
        target.blit(pygame.transform.scale_by(internal, scale), rect)


def ui_layout(window_size: tuple[int, int], smaller: int = 0) -> tuple[int, tuple[int, int]]:
    """Scale and size of the surface for the menus. They cover the same part of the window
    as the world, drawn `smaller` whole steps smaller when the window has room for that."""
    big, _ = fit(window_size)
    scale = max(1, big - smaller)
    return scale, (INTERNAL_SIZE[0] * big // scale, INTERNAL_SIZE[1] * big // scale)


def window_to_ui(pos: tuple[int, int], window_size: tuple[int, int], smaller: int = 0):
    """Turn a window position into a menu pixel, or None on the borders."""
    _, rect = fit(window_size)
    scale, size = ui_layout(window_size, smaller)
    x, y = (pos[0] - rect.x) // scale, (pos[1] - rect.y) // scale
    return (x, y) if 0 <= x < size[0] and 0 <= y < size[1] else None
