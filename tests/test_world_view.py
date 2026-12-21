import pygame
import pytest

from game.core.world import World
from game.render.camera import ZOOMS, Camera
from game.render.renderer import Renderer
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE, fit, window_to_internal
from game.render.world_view import WorldView


def solid(color):
    piece = pygame.Surface((16, 16), pygame.SRCALPHA)
    piece.fill(color)
    return StackSprite([piece])


@pytest.mark.parametrize("zoom", ZOOMS)
@pytest.mark.parametrize("center", [(320, 320), (301.37, 288.81), (0, 0), (640, 640)])
def test_hovered_tile_is_the_tile_drawn_there(zoom, center):
    """Paint each tile its own color, then compare every pixel with the hover result."""
    view = WorldView(World())
    view.tufts.clear()
    colors = {}
    for i, tile in enumerate(view.world.tiles):
        color = (tile.x + 1, tile.y + 1, 0)
        colors[color] = tile
        view.ground[i] = (solid(color),) * 2
    camera = Camera(*center, zoom)
    surface = pygame.Surface(INTERNAL_SIZE)
    renderer = Renderer(camera)
    view.queue(renderer)
    renderer.flush(surface)
    for sy in range(0, 270):
        for sx in range(sy % 5, 480, 5):
            assert view.tile_at(camera, (sx, sy)) is colors.get(tuple(surface.get_at((sx, sy)))[:3])


def test_locked_land_is_darker():
    view = WorldView(World())
    camera = Camera(320, 320)
    surface = pygame.Surface(INTERNAL_SIZE)
    renderer = Renderer(camera)
    view.tufts.clear()
    view.queue(renderer)
    renderer.flush(surface)

    def light(tx, ty):
        return sum(surface.get_at(camera.world_to_screen(tx * 16 + 8, ty * 16 + 8))[:3])

    assert light(16, 20) < 0.7 * light(17, 20)


@pytest.mark.parametrize("window", [(1280, 720), (1501, 903), (480, 270)])
def test_window_to_internal(window):
    scale, rect = fit(window)
    assert window_to_internal(rect.topleft, window) == (0, 0)
    assert window_to_internal((rect.right - 1, rect.bottom - 1), window) == (479, 269)
    assert window_to_internal((rect.right, rect.top), window) is None
    assert window_to_internal((rect.left - 1, rect.top), window) is None


@pytest.mark.parametrize("spot", [(240, 135), (10, 250), (400, 33)])
def test_wheel_zoom_keeps_the_same_tile_under_the_mouse(spot):
    view = WorldView(World())
    camera = Camera(325.5, 311.25, 2)
    # Aim at the middle of a tile, so one pixel of snapping cannot change the answer.
    tile = view.tile_at(camera, spot)
    spot = camera.world_to_screen(tile.x * 16 + 8, tile.y * 16 + 8)
    for steps in (1, 1, -1, -1, -1, 1):
        camera.step_zoom(steps, spot)
        assert view.tile_at(camera, spot) is tile


def test_camera_stays_over_the_world():
    camera = Camera(320, 320)
    camera.pan(-99999, 99999)
    camera.clamp((640, 640))
    assert (camera.x, camera.y) == (0, 640)
