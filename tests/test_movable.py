"""Dragging buttons, menus and panels to another place."""

import pygame
import pytest

from game.app import App
from game.core.hints import Hints
from game.core.save import SaveStore
from game.core.sim import Simulation
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import load_item_sprites
from game.settings import Settings, SettingsFile
from game.ui.root import MENUS, GameUi

SIZES = (INTERNAL_SIZE, (640, 360), (960, 540))


@pytest.fixture
def ui():
    sim = Simulation()
    ui = GameUi(sim, load_item_sprites(sim.economy.items), hints=Hints(sim))
    ui.update(0)
    return ui


def pieces(ui):
    return {name: piece for name, piece, _ in ui._pieces()}


def handle(piece):
    return piece.grip_spot.center


def drag(ui, piece, to):
    """Move the piece by its grip, so that its corner gets to this place."""
    start = handle(piece)
    assert ui.grab(start)
    ui.drag((start[0] + to[0] - piece.rect.x, start[1] + to[1] - piece.rect.y))
    ui.drop()
    ui.release()
    ui.update(0)


def test_everything_can_be_dragged_and_says_so(ui):
    ui.sim.economy.gold = 1000
    assert ui.sim.build("mill", 18, 21)
    ui.open_building(next(iter(ui.sim.production)))        # the recipe menu needs one
    names = set(pieces(ui))
    assert {"gold", "sell", "auto", "hint"} < names
    assert {f"button {m}" for m in MENUS} | {f"menu {m}" for m in MENUS} <= names
    surface = pygame.Surface(INTERNAL_SIZE)
    for name in sorted(names):
        ui.menu = name[5:] if name.startswith("menu") else None
        ui.update(0)
        piece = pieces(ui)[name]
        assert piece.grip and piece.rect.contains(piece.grip_spot)
        drag(ui, piece, (120, 9))
        assert piece.rect.topleft == (120, min(9, INTERNAL_SIZE[1] - piece.rect.height)), name
        ui.draw(surface, handle(piece), None)
        assert ui.on_grip(handle(piece))
        ui.settings.layout = {}
        ui.update(0)


def test_dots_do_not_touch_the_text(ui):
    font = ui.skin.font
    for name, piece in pieces(ui).items():
        text = getattr(piece, "text", None)
        if text is not None:
            width = font.width(text() if callable(text) else text)
            assert piece.rect.centerx + 4 - width / 2 >= piece.grip_spot.right, name
            assert piece.rect.centerx + 4 + width / 2 <= piece.rect.right - 1, name


def test_a_click_still_works_and_a_drag_does_not_click(ui):
    button = ui.toolbar.children[0]
    assert ui.grab(button.rect.center)
    ui.drag((button.rect.centerx + 2, button.rect.centery))
    assert ui.menu is None                     # not before the mouse goes up
    ui.drop()
    assert ui.menu == "Seeds" and not ui.settings.layout
    ui.close()
    drag(ui, button, (200, 100))
    assert ui.menu is None and button.rect.topleft == (200, 100)
    ui.grab(button.rect.center)
    ui.drop()
    assert ui.menu == "Seeds"                  # it works at its new place


def test_insides_of_a_menu_are_clicked_at_once(ui):
    ui.open("Seeds")
    menu = ui.menus["Seeds"]
    for widget, rect in menu.hit_boxes():
        assert not ui.grab(rect.center), widget
    assert not ui.grab((menu.rect.centerx, menu.rect.bottom - 5))
    assert ui.grab((menu.rect.x + 30, menu.rect.y + 9))


def test_what_is_inside_moves_along(ui):
    ui.open("Shop")
    menu = ui.menus["Shop"]
    before = [rect.move(-menu.rect.x, -menu.rect.y) for _, rect in menu.hit_boxes()]
    drag(ui, menu, (290, 4))
    assert [rect.move(-menu.rect.x, -menu.rect.y) for _, rect in menu.hit_boxes()] == before
    assert ui.contains((menu.rect.x + 5, 100)) and not ui.contains((60, 100))


def test_nothing_gets_lost_outside(ui):
    for to in ((-500, -500), (9999, 9999), (-500, 9999)):
        for name in ("gold", "sell", "button Goals", "hint"):
            piece = pieces(ui)[name]
            drag(ui, piece, to)
            assert pygame.Rect((0, 0), INTERNAL_SIZE).contains(piece.rect)
    for i in range(12):                        # the gold panel grows downward
        ui.sim.economy.storage.add(list(ui.sim.economy.items)[i], 5)
    ui.update(0)
    assert pygame.Rect((0, 0), INTERNAL_SIZE).contains(ui.hud.panel.rect)
    ui.hud.say("Hello", 5)
    ui.draw(pygame.Surface(INTERNAL_SIZE), None, None)


@pytest.mark.parametrize("size", SIZES)
def test_places_fit_every_menu_size(ui, size):
    drag(ui, ui.hud.sell_button, (0, 0))
    drag(ui, ui.toolbar.children[2], (9999, 9999))
    ui.resize(size)
    ui.update(0)
    assert ui.hud.sell_button.rect.topleft == (0, 0)
    assert ui.toolbar.children[2].rect.bottomright == size
    assert ui.hud.auto_button.rect.right == size[0] - 4    # not dragged: at its usual place


def test_topmost_piece_is_the_one_that_is_used(ui):
    first, second = ui.toolbar.children[0], ui.toolbar.children[1]
    drag(ui, second, first.rect.topleft)
    ui.grab(first.rect.center)
    ui.drop()
    assert ui.menu == MENUS[0]
    # Drawn in the opposite order of the clicks, so what is seen is what is clicked.
    ui.close()
    both, alone = pygame.Surface(INTERNAL_SIZE), pygame.Surface(INTERNAL_SIZE)
    ui.toolbar.draw(both, ui.skin, None)
    first.draw(alone, ui.skin, None)
    assert (pygame.image.tobytes(both.subsurface(first.rect), "RGB")
            == pygame.image.tobytes(alone.subsurface(first.rect), "RGB"))


def test_windows_like_settings_move_until_closed(ui):
    ui.show_settings()
    popup = ui.popup
    x = popup.rect.x
    assert ui.grab(handle(popup))
    ui.drag((handle(popup)[0] + 60, handle(popup)[1]))
    ui.drop()
    assert popup.rect.x == x + 60 and not ui.settings.layout
    ui.close_popup()
    ui.show_title(True)
    assert not ui.popup.grip and not ui.grab(ui.popup.rect.midtop)


def test_put_buttons_back(ui):
    usual = {name: piece.rect.topleft for name, piece in pieces(ui).items()}
    drag(ui, ui.hud.panel, (30, 30))
    drag(ui, ui.toolbar.children[4], (300, 60))
    ui.show_settings()
    button = next(w for w, _ in ui.popup.hit_boxes() if getattr(w, "text", "") == "Put buttons back")
    assert button.enabled()
    ui.click(button.rect.center)
    ui.update(0)
    assert {n: p.rect.topleft for n, p in pieces(ui).items()} == usual and not button.enabled()


@pytest.mark.parametrize("layout", [None, 3, [], {"gold": 4}, {"gold": [0.5]}, {"gold": [2, 0]},
                                    {"gold": ["a", 0]}, {"gold": [float("nan"), 0]}])
def test_odd_layouts_are_ignored(layout):
    assert Settings(layout=layout).layout == {}
    assert Settings(layout={"gold": [0.5, 1], "sell": None}).layout == {"gold": [0.5, 1]}


@pytest.mark.parametrize("on_desktop", [False, True])
def test_with_the_real_mouse_events(tmp_path, monkeypatch, on_desktop):
    monkeypatch.setattr("game.desktop.work_areas", lambda: [pygame.Rect(0, 0, 1920, 1032)])
    monkeypatch.setattr("game.desktop.cursor", lambda: (0, 0))
    app = App(hidden=True, on_desktop=on_desktop, store=SaveStore(tmp_path),
              settings_file=SettingsFile(tmp_path))
    app.ui.update(0)
    spot = [app.ui.hud.sell_button.rect.center]
    monkeypatch.setattr(app, "ui_mouse", lambda: spot[0])
    monkeypatch.setattr(app, "mouse_pos", lambda: spot[0])
    camera = app.camera.x, app.camera.y
    app.handle_event(pygame.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0)))
    assert app.carry is None                   # the farm itself is not picked up
    spot[0] = 250, 60
    app.update_hover()
    app.handle_event(pygame.Event(pygame.MOUSEBUTTONUP, button=1, pos=(0, 0)))
    app.ui.update(0)
    assert app.ui.hud.sell_button.rect.center == (250, 60)
    assert (app.camera.x, app.camera.y) == camera
    app.write_settings()
    app.close()
    again = App(hidden=True, store=SaveStore(tmp_path), settings_file=SettingsFile(tmp_path))
    again.ui.update(0)
    assert abs(again.ui.hud.sell_button.rect.centerx - 250) <= 1
    again.close()
