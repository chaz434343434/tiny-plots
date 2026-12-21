"""The farm as a part of the desktop: a borderless window in which one color is see-through.

Clicks on see-through pixels go to whatever is behind the window. The math for placing the
window and framing the farm in it is kept free of Windows calls, so it can be tested.
"""

import math
import sys

import pygame

from game.render.camera import ZOOMS, Camera
from game.render.cutout import CLEAR
from game.render.scene import SLAB
from game.render.stack import TILT
from game.render.viewport import INTERNAL_SIZE, fit

KEY = CLEAR                # the see-through color
AVAILABLE = sys.platform == "win32"
MIN_ZOOM = 2               # farther out the fellas are too small to enjoy
# Unzoomed pixels kept free above the farm, for what stands on its back row: the highest is a
# fella with full hands and a bubble over them (tests/test_headroom.py).
HEADROOM = 36
GLIDE = 9                  # how fast the farm slides to a new place, per second

if AVAILABLE:
    import ctypes
    from ctypes import wintypes

    GWL_EXSTYLE, WS_EX_LAYERED, LWA_COLORKEY = -20, 0x00080000, 1
    _user32 = ctypes.WinDLL("user32")
    _user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF,
                                                   wintypes.BYTE, wintypes.DWORD]
    _user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]

    class _MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                    ("work", wintypes.RECT), ("flags", wintypes.DWORD)]


# Windows

def see_through(handle: int, on: bool) -> None:
    style = _user32.GetWindowLongPtrW(handle, GWL_EXSTYLE)
    style = style | WS_EX_LAYERED if on else style & ~WS_EX_LAYERED
    _user32.SetWindowLongPtrW(handle, GWL_EXSTYLE, style)
    if on:
        red, green, blue = KEY
        _user32.SetLayeredWindowAttributes(handle, red | green << 8 | blue << 16, 255,
                                           LWA_COLORKEY)


def work_areas() -> list[pygame.Rect]:
    """The screens without their taskbars, the main one first."""
    found = []
    if AVAILABLE:
        def look(monitor, _dc, _rect, _data):
            info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
            if _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                r = info.work
                found.append((not info.flags & 1,
                              pygame.Rect(r.left, r.top, r.right - r.left, r.bottom - r.top)))
            return 1
        kind = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                  ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
        _user32.EnumDisplayMonitors(None, None, kind(look), 0)
        found.sort(key=lambda entry: entry[0])
    return [area for _, area in found] or [pygame.Rect(0, 0, 1280, 720)]


def cursor() -> tuple[int, int]:
    """The mouse on the whole desktop."""
    point = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


# Where the window goes

def window_rect(spot, step: int, areas: list[pygame.Rect]) -> tuple[pygame.Rect, tuple[int, int]]:
    """The window for a farm with its middle at `spot` on the desktop (None: at the bottom of
    the main screen), and how far from the window's middle the farm then is, in game pixels.
    The whole window stays on one screen, so menus can always be reached.
    `step` is 0 for the largest size, then 1 and 2."""
    area = areas[0]
    if spot is not None:
        def away(a: pygame.Rect) -> int:
            return (max(a.left - spot[0], 0, spot[0] - a.right)
                    + max(a.top - spot[1], 0, spot[1] - a.bottom))
        area = min(areas, key=away)
    scale = max(1, math.ceil(fit(area.size)[0] * (3 - step) / 3))
    rect = pygame.Rect(0, 0, INTERNAL_SIZE[0] * scale, INTERNAL_SIZE[1] * scale)
    if spot is None:
        rect.midbottom = area.midbottom
        return rect, (0, INTERNAL_SIZE[1])                 # as low as there is room
    rect.center = spot
    rect.clamp_ip(area)
    return rect, (round((spot[0] - rect.centerx) / scale), round((spot[1] - rect.centery) / scale))


def area_of(box: pygame.Rect, areas: list[pygame.Rect]) -> pygame.Rect:
    """The screen a farm's box is on (window_rect keeps it on one)."""
    return next((a for a in areas if a.contains(box)), None) or max(
        areas, key=lambda a: a.clip(box).width * a.clip(box).height)


# Framing the farm

def best_zoom(farm: pygame.Rect, room: pygame.Rect) -> int:
    """The closest zoom that shows the whole farm, whichever way it is turned."""
    across = math.hypot(*farm.size)
    for zoom in reversed(ZOOMS):
        if (across * zoom <= room.width
                and (across * TILT + HEADROOM + SLAB) * zoom <= room.height):
            return max(zoom, MIN_ZOOM)
    return MIN_ZOOM


def extent(camera: Camera, farm: pygame.Rect) -> tuple[float, float, float, float]:
    """Left, right, top and bottom of the farm on the screen if the view's middle were at 0, 0."""
    corners = [camera.to_view(x, y) for x in (farm.left, farm.right) for y in (farm.top, farm.bottom)]
    xs, ys, zoom = [c[0] for c in corners], [c[1] for c in corners], camera.zoom
    return (min(xs) * zoom, max(xs) * zoom, (min(ys) * TILT - HEADROOM) * zoom,
            (max(ys) * TILT + SLAB) * zoom)


def frame(camera: Camera, farm: pygame.Rect, room: pygame.Rect, offset=(0, 0),
          seconds: float | None = None) -> None:
    """Move the camera so the farm fills `room` on the screen, without needless empty space.
    A side that fits goes to the middle of the window plus `offset`, as far as there is room.
    A longer side can be looked along, but never past its end. None as seconds: at once."""
    left, right, top, bottom = extent(camera, farm)
    scales = camera.zoom, camera.zoom * TILT
    now, goal = camera.to_view(camera.x, camera.y), []
    for i, (low, high, near, far) in enumerate(((left, right, room.left, room.right),
                                                (top, bottom, room.top, room.bottom))):
        middle, half = INTERNAL_SIZE[i] / 2, (high - low) / 2
        if high - low <= far - near:
            # Beside an open menu: centered there.
            spot = near + far if room.width < INTERNAL_SIZE[0] else 2 * middle
            spot = max(near + half, min(far - half, spot / 2 + offset[i]))
            want = ((low + high) / 2 - spot + middle) / scales[i]
            if seconds is not None and abs(want - now[i]) * scales[i] > 0.5:
                want = now[i] + (want - now[i]) * min(1.0, seconds * GLIDE)
        else:
            want = max((low + middle - near) / scales[i],
                       min((high + middle - far) / scales[i], now[i]))
        goal.append(want)
    camera.x, camera.y = camera.from_view(*goal)
