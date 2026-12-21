"""The optional note about the CC Game Launcher."""

import pygame
import pytest

from game.core.sim import Simulation
from game.render.world_view import load_item_sprites
from game.ui import launcher_note
from game.ui.root import GameUi
from game.ui.screens import LAUNCHER


@pytest.fixture
def ui():
    sim = Simulation()
    return GameUi(sim, load_item_sprites(sim.economy.items))


def texts(panel):
    return [w.text for w, _ in panel.hit_boxes() if isinstance(getattr(w, "text", None), str)]


def press(ui, text):
    widget, rect = next((w, r) for w, r in ui.popup.hit_boxes() if getattr(w, "text", "") == text)
    ui.click(rect.center)


@pytest.mark.parametrize("menu", ["title", "pause"])
def test_not_now_hides_it_in_every_cc_game(ui, own_appdata, menu):
    ui.show_title(True) if menu == "title" else ui.show_pause()
    column = ui.popup
    height = column.rect.height
    assert LAUNCHER in texts(column)
    press(ui, LAUNCHER)
    assert launcher_note.TITLE in [ui.popup.children[0].text]
    ui.draw(pygame.Surface(ui.size), ui.popup.rect.center, None)
    note, font = ui.popup, ui.skin.font
    assert font.width(launcher_note.TEXT) <= note.rect.width - 2 * note.PAD
    assert font.width(launcher_note.TITLE) + note.PAD < note.grip_spot.left
    press(ui, "Not now")
    assert (own_appdata / "CC Games" / "launcher_note_closed").exists()
    assert ui.popup is column and LAUNCHER not in texts(column)
    assert column.rect.height == height - column.STEP
    boxes = [r for _, r in column.hit_boxes()]
    assert all(column.rect.contains(r) for r in boxes)
    assert all(not a.colliderect(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    ui.close_popups()
    ui.show_title(True)
    assert LAUNCHER not in texts(ui.popup)


def test_get_it_opens_the_page(ui, monkeypatch, own_appdata):
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    ui.show_pause()
    press(ui, LAUNCHER)
    press(ui, "Get it")
    assert opened == [launcher_note.PAGE] and LAUNCHER in texts(ui.popup)   # asks again later
    assert not (own_appdata / "CC Games").exists()


def test_not_offered_when_the_launcher_is_there(ui, own_appdata):
    (own_appdata / "CCGameLauncher").mkdir()
    ui.show_title(False)
    assert LAUNCHER not in texts(ui.popup)
    ui.show_pause()
    assert LAUNCHER not in texts(ui.popup)
