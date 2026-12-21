import pygame
import pytest

from game.render.viewport import INTERNAL_SIZE, fit, present


@pytest.mark.parametrize("window, scale, rect", [
    ((480, 270), 1, (0, 0, 480, 270)),
    ((1280, 720), 2, (160, 90, 960, 540)),
    ((1920, 1080), 4, (0, 0, 1920, 1080)),
    ((1000, 2000), 2, (20, 730, 960, 540)),
    ((300, 200), 1, (-90, -35, 480, 270)),
])
def test_fit(window, scale, rect):
    assert fit(window) == (scale, pygame.Rect(rect))


def test_present_keeps_pixels_sharp():
    internal = pygame.Surface(INTERNAL_SIZE)
    for x in range(480):
        for y in range(270):
            internal.set_at((x, y), (255, 255, 255) if (x + y) % 2 else (0, 0, 0))
    window = pygame.Surface((1501, 903))
    present(internal, window, (9, 9, 9))
    scale, rect = fit(window.get_size())
    assert scale == 3
    assert window.get_at((rect.left - 1, 400))[:3] == (9, 9, 9)
    for x in range(rect.left, rect.right, 7):
        for y in range(rect.top, rect.bottom, 7):
            source = internal.get_at(((x - rect.left) // 3, (y - rect.top) // 3))
            assert window.get_at((x, y)) == source
