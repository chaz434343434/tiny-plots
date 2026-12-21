"""The farm on the desktop, and crates that show what is stored."""

import random

import pygame
import pytest

from game import desktop
from game.app import App
from game.core.save import SaveStore
from game.core.sim import Simulation
from game.render.crate import FILL, contents
from game.render.cutout import CLEAR
from game.settings import DESKTOP_SIZES, Settings, SettingsFile
from game.stress import stress_farm
from game.ui.tools import Tool

MAIN, SIDE = pygame.Rect(0, 0, 1920, 1032), pygame.Rect(1920, -200, 1280, 984)


@pytest.fixture
def mouse(monkeypatch):
    """A pretend mouse on pretend screens."""
    state = {"at": (960, 900), "over": False}
    monkeypatch.setattr(desktop, "work_areas", lambda: [MAIN, SIDE])
    monkeypatch.setattr(desktop, "cursor", lambda: state["at"])
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: state["over"])
    return state


@pytest.fixture
def make(mouse, tmp_path):
    apps = []

    def make(sim=None, **kwargs):
        apps.append(App(hidden=True, on_desktop=True, sim=sim, **kwargs))
        run(apps[-1])
        return apps[-1]
    yield make
    for app in apps:
        app.close()


def run(app, frames=60):
    for _ in range(frames):
        if app.settings != app.settings_applied:
            app.apply_settings()
        app.move_carry()
        if app.overlay:
            app.frame_farm(1 / 30)
        app.view.update(1 / 30)
        app.ui.update(1 / 30)
    app.draw(1)


def farm_alone(app):
    """The picture while nobody looks."""
    app.ui.resting = True
    app.draw(1)
    return app.internal


# Where the window goes

@pytest.mark.parametrize("area", [MAIN, pygame.Rect(0, 0, 1366, 728), pygame.Rect(0, 0, 2560, 1392),
                                  pygame.Rect(0, 0, 3840, 2112)])
def test_window_stays_on_the_screen(area):
    sizes = []
    for step in range(len(DESKTOP_SIZES)):
        rect, offset = desktop.window_rect(None, step, [area])
        assert area.contains(rect) and rect.bottom == area.bottom and offset[1] > 0
        assert rect.width % 480 == rect.height % 270 == 0
        sizes.append(rect.width)
        for spot in ([0, 0], [-5000, 9000], list(area.center), [area.right, area.top]):
            assert area.contains(desktop.window_rect(spot, step, [area])[0])
    assert sizes == sorted(sizes, reverse=True)


def test_window_follows_the_farm_to_another_screen():
    rect, _ = desktop.window_rect([2500, 300], 1, [MAIN, SIDE])
    assert SIDE.contains(rect)
    rect, offset = desktop.window_rect([2500, 300], 1, [MAIN])     # that screen is gone
    assert MAIN.contains(rect) and offset[0] > 0


# What is on it

def test_only_the_farm_is_drawn(make):
    """Also with shadows, at every time of day and from every side."""
    sim = Simulation()
    for tile in sim.world.tiles:
        if tile.owned and not tile.occupant:
            sim.world.set_plot(tile.x, tile.y, "carrot")
    for _ in range(1500):
        sim.tick()
    app = make(sim)
    app.particles.items.clear()
    for share in (0.0, 0.3, 0.6, 0.75, 0.95):
        app.sim.ticks = int(share * 600 * 20)
        for turn in range(8):
            app.camera.rotate(5)
            run(app, 40)
            image = farm_alone(app)
            for corner in ((0, 0), (479, 0), (0, 269), (479, 269), (0, 130), (479, 130)):
                assert image.get_at(corner)[:3] == CLEAR
            empty = pygame.mask.from_threshold(image, CLEAR, (1, 1, 1, 255))
            assert 0.4 < empty.count() / (480 * 270) < 0.9
            dark = pygame.mask.from_threshold(image, (6, 0, 5), (7, 4, 7, 255))
            dark.erase(empty, (0, 0))          # leftovers of shadows on the see-through color
            assert dark.count() == 0, (share, turn)


def test_whole_farm_is_shown_and_fellas_are_never_tiny(make):
    app = make()
    for turn in range(16):
        app.camera.rotate(4)
        run(app)
        left, right, top, bottom = desktop.extent(app.camera, app.farm)
        cx, cy = app.camera.world_to_screen(*app.farm.center)
        assert cx - (right - left) / 2 >= -2 and cx + (right - left) / 2 <= 482
        assert app.camera.zoom >= desktop.MIN_ZOOM
    app.zoom_view(-5)
    run(app)
    assert app.camera.zoom == desktop.best_zoom(app.farm, app.room()) and app.whole
    app.zoom_view(1)
    run(app)
    assert app.camera.zoom == desktop.MIN_ZOOM + 1 and not app.whole


def test_big_farm_fills_the_window_wherever_you_look(make):
    app = make(stress_farm(4, 300))
    app.settings.hints = False                 # the card would get its own strip
    for dx, dy in ((-9999, 0), (0, -9999), (9999, 0), (0, 9999), (-9999, 9999)):
        app.camera.pan(dx, dy)
        run(app)
        image = farm_alone(app)
        empty = pygame.mask.from_threshold(image, CLEAR, (1, 1, 1, 255)).count()
        sky = 480 * desktop.HEADROOM * app.camera.zoom          # kept free for bubbles
        assert empty < 480 * 270 * 0.12 + sky  # only the strip of sky and earth at an edge


def test_land_for_sale_shows_up_while_buying(make):
    app = make()
    view, world = app.view, app.sim.world
    owned = sum(t.owned for t in world.tiles)
    assert sum(view.shows(t) for t in world.tiles) == owned
    app.sim.economy.gold = 10**6
    app.ui.tools.pick(Tool.LAND)
    run(app)
    sale = [t for t in world.tiles if view.shows(t) and not t.owned]
    assert sale and all(world.touches_owned(t.x, t.y) for t in sale)
    for tile in sale:                          # each of them can be pointed at and bought
        spot = app.camera.world_to_screen(tile.x * 16 + 8, tile.y * 16 + 8)
        assert view.tile_at(app.camera, spot) is tile
    assert app.sim.buy_land(sale[0].x, sale[0].y)
    app.ui.tools.cancel()
    run(app)
    assert sum(view.shows(t) for t in world.tiles) == owned + 1
    hidden = next(t for t in world.tiles if not view.shows(t) and world.touches_owned(t.x, t.y))
    spot = app.camera.world_to_screen(hidden.x * 16 + 8, hidden.y * 16 + 8)
    assert view.tile_at(app.camera, spot) is None


def test_view_holds_still_while_land_is_dragged_over(make):
    app = make()
    app.sim.economy.gold = 10**6
    app.ui.tools.pick(Tool.LAND)
    run(app)
    before = app.camera.x, app.camera.y, app.camera.zoom
    app.dragging = True
    tile = next(t for t in app.sim.world.tiles if app.view.shows(t) and not t.owned)
    app.sim.buy_land(tile.x, tile.y)
    run(app)
    assert (app.camera.x, app.camera.y, app.camera.zoom) == before


def test_farm_is_clear_of_an_open_menu_and_the_hint(make):
    app = make()
    for name in ("Seeds", "Build"):
        app.ui.open(name)
        run(app, 200)
        for tile in (t for t in app.sim.world.tiles if t.owned):
            spot = app.camera.world_to_screen(tile.x * 16 + 8, tile.y * 16 + 8)
            assert not app.ui.menus[name].rect.collidepoint(spot)
            assert app.ui.hint_shown and not app.ui.hint_card.rect.collidepoint(spot)
            assert not app.ui.toolbar.rect.collidepoint(spot)


def test_menus_go_away_when_nobody_looks(make, mouse):
    app = make()
    run(app, 400)
    assert app.ui.resting and not app.ui.layers and not app.ui.contains((20, 260))
    mouse["over"] = True
    run(app, 1)
    assert not app.ui.resting and app.ui.layers
    mouse["over"] = False
    app.ui.open("Shop")
    run(app, 400)
    assert not app.ui.resting


# Moving it

def click(app, kind):
    app.handle_event(pygame.Event(kind, button=pygame.BUTTON_LEFT, pos=(0, 0)))


def test_farm_can_be_dragged_and_stays_there(make, mouse, monkeypatch, tmp_path):
    app = make(store=SaveStore(tmp_path), settings_file=SettingsFile(tmp_path))
    app.ui.settings.hints = False
    mouse["over"] = True
    opened = []
    monkeypatch.setattr(app, "look_at", opened.append)
    monkeypatch.setattr(app, "mouse_pos", lambda: (240, 200))
    monkeypatch.setattr(app, "ui_mouse", lambda: (240, 200))
    run(app)

    def farm_on_desktop():
        rect, _ = desktop.window_rect(app.settings.desktop_spot, 1, [MAIN, SIDE])
        x, y = app.camera.world_to_screen(*app.farm.center)
        return pygame.Vector2(rect.x + 2 * x, rect.y + 2 * y)

    before = farm_on_desktop()
    click(app, pygame.MOUSEBUTTONDOWN)
    run(app, 5)
    click(app, pygame.MOUSEBUTTONUP)
    assert len(opened) == 1 and app.settings.desktop_spot is None      # just a click
    click(app, pygame.MOUSEBUTTONDOWN)
    for step in range(1, 11):
        mouse["at"] = 960 - 40 * step, 900 - 30 * step
        run(app, 2)
        moved = farm_on_desktop() - before
        assert moved.distance_to((-40 * step, -30 * step)) < 8         # stays under the mouse
    click(app, pygame.MOUSEBUTTONUP)
    assert len(opened) == 1
    app.write_settings()
    assert SettingsFile(tmp_path).load().desktop_spot == app.settings.desktop_spot != None
    mouse["at"] = 0, 0
    run(app)
    assert (farm_on_desktop() - before).distance_to((-400, -300)) < 8


@pytest.mark.parametrize("spot", [[1], "x", [1.5, 2], [True, 3], [10**9, 0], {}])
def test_odd_spots_are_ignored(spot):
    assert Settings(desktop_spot=spot).desktop_spot is None
    assert Settings(desktop_spot=[-40, 7]).desktop_spot == [-40, 7]


def test_back_to_a_window_and_again(make):
    app = make()
    assert app.overlay and app.box[1].size == (960, 540) and app.window.size == MAIN.size
    app.settings.desktop = False
    run(app, 2)
    assert not app.overlay and not app.view.island and app.ui.dims and app.window.size == (1280, 720)
    app.draw(1)
    assert app.internal.get_at((0, 0))[:3] != CLEAR
    app.settings.desktop, app.settings.desktop_size = True, "Large"
    run(app, 2)
    assert app.overlay and app.box[1].size == (1440, 810) and app.window.size == MAIN.size


def test_pause_menu_does_not_darken_the_desktop(make):
    app = make()
    app.ui.show_pause()
    run(app)
    assert app.internal.get_at((0, 0))[:3] == CLEAR


# Crates

def test_contents_of_a_crate():
    assert contents([]) == contents([("carrot", 0)]) == ()
    assert contents([("carrot", 1)]) == ("carrot",)
    for total, spots in ((2, 2), (4, 4), (7, 4), (8, 5), (15, 6), (400, len(FILL))):
        assert contents([("carrot", total)]) == ("carrot",) * spots
    mixed = contents([("carrot", 90), ("wheat", 1), ("jam", 9)])
    assert set(mixed) == {"carrot", "wheat", "jam"} and mixed.count("carrot") > mixed.count("jam")
    assert contents([("a", 3), ("b", 2)]) == contents([("b", 2), ("a", 3)])
    rng = random.Random(3)
    for _ in range(300):
        stock = [(f"i{i}", rng.choice((1, 2, 9, 200))) for i in range(rng.randint(1, 12))]
        shown = contents(stock)
        assert 1 <= len(shown) <= len(FILL) and all(shown.count(k) <= n for k, n in stock)


def test_crate_changes_with_the_storage(make):
    app = make()
    storage = app.sim.economy.storage
    crate = next(s for s in app.view.scene.standing if s.crate)
    looks = []
    for item_id in ("carrot", "tomato", "jam"):
        looks.append(crate.sprite)
        storage.add(item_id, 3)
        run(app, 4)
        crate = next(s for s in app.view.scene.standing if s.crate)
    looks.append(crate.sprite)
    assert len({id(sprite) for sprite in looks}) == 4
    for item_id in ("carrot", "tomato", "jam"):
        storage.take(item_id, 3)
    run(app, 4)
    assert next(s for s in app.view.scene.standing if s.crate).sprite is looks[0]


# The real window (never shown)

def test_real_window_becomes_see_through():
    app = App(hidden=True, on_desktop=False)
    if not desktop.AVAILABLE or pygame.display.get_driver() != "windows":
        app.close()
        pytest.skip("needs real Windows windows")
    import ctypes
    from ctypes import wintypes
    user32, handle = ctypes.WinDLL("user32"), wintypes.HWND(app.window.handle)
    app.can_overlay, app.hidden = True, False
    app.settings.on_top = True
    app.apply_settings()
    color, alpha, flags = wintypes.DWORD(), wintypes.BYTE(), wintypes.DWORD()
    assert user32.GetLayeredWindowAttributes(handle, ctypes.byref(color), ctypes.byref(alpha),
                                             ctypes.byref(flags))
    red, green, blue = CLEAR
    assert color.value == red | green << 8 | blue << 16 and flags.value == 1
    assert app.window.borderless and app.window.always_on_top
    assert any(a.contains(pygame.Rect(app.window.position, app.window.size))
               for a in desktop.work_areas())
    assert len(desktop.cursor()) == 2
    app.settings.desktop = False
    app.apply_settings()
    assert not app.window.borderless and not app.window.always_on_top and app.window.resizable
    assert not user32.GetWindowLongW(handle, -20) & 0x80000
    assert not user32.IsWindowVisible(handle)
    app.close()
