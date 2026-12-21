"""Title screen, pause, settings, sounds, hints and the guide."""

import json
import os
import re
import time
from pathlib import Path

import pygame
import pytest

from game.app import App, busy_parts
from game.audio import FADE_SECONDS, SONGS, Audio
from game.core.hints import EXPERIENCED, Hints, load_hints
from game.core.save import SaveStore
from game.core.sim import Simulation
from game.core.tile import Tile
from game.render.particles import Particles
from game.render.viewport import INTERNAL_SIZE, fit, ui_layout, window_to_ui
from game.render.world_view import load_item_sprites
from game.settings import AUTOSAVE_CHOICES, MENU_SIZES, Settings, SettingsFile
from game.ui.guide import TABS
from game.ui.root import GameUi
from game.ui.tools import Tool
from game.ui.widgets import Button, Label, Row, ScrollList, Slider

SIZES = (INTERNAL_SIZE, (640, 360), (960, 540))


@pytest.fixture
def ui():
    sim = Simulation()
    ui = GameUi(sim, load_item_sprites(sim.economy.items), hints=Hints(sim))
    ui.update(0)
    return ui


@pytest.fixture
def make_app(tmp_path):
    apps = []

    def make(**kwargs):
        apps.append(App(hidden=True, store=SaveStore(tmp_path),
                        settings_file=SettingsFile(tmp_path), **kwargs))
        return apps[-1]
    yield make
    for app in apps:
        app.close()


def run(app, seconds=0.08):
    app.running = True
    app.run(seconds)


def press(ui, text):
    """Click the button with this text on the topmost popup or menu."""
    for layer in ui.layers:
        for widget, rect in layer.hit_boxes():
            if isinstance(widget, Button) and text in (
                    widget.text, widget.text() if callable(widget.text) else ""):
                ui.click(rect.center)
                ui.release()
                return
    raise AssertionError(f"no {text!r} on screen")


# Settings

def test_settings_survive_a_restart(tmp_path):
    file = SettingsFile(tmp_path / "new")
    assert file.load() == Settings()
    changed = Settings(master=0.25, music=0, fullscreen=True, menu_size="Small", autosave=300,
                       reduced_motion=True, hints=False)
    assert file.save(changed)
    assert file.load() == changed


@pytest.mark.parametrize("text", ["", "[1]", "null", "{", '{"master": "loud", "sfx": 7, "autosave": 0}',
                                  '{"menu_size": 3, "hints": "no", "old_option": 1, "music": true}',
                                  '{"menu_size": [], "autosave": {}}'])
def test_bad_settings_go_back_to_the_defaults(tmp_path, text):
    file = SettingsFile(tmp_path)
    file.path.write_text(text)
    assert file.load() == Settings()


def test_settings_are_apart_from_the_farm(make_app, tmp_path):
    app = make_app()
    run(app)
    assert not (tmp_path / "settings.json").exists()       # nothing was changed
    app.settings.music = 0.1
    app.settings.reduced_motion = True
    run(app)
    assert json.loads((tmp_path / "settings.json").read_text())["music"] == 0.1
    assert "reduced_motion" not in (tmp_path / "farm.json").read_text()
    assert app.view.still and app.view.wind(50, 50) == 0
    assert make_app().settings == app.settings


def test_autosave_interval(make_app):
    app = make_app()
    app.settings.autosave = 30
    run(app)
    assert app.save_in <= 30
    app.save_in = 0
    run(app)
    assert 29 < app.save_in <= 30


def test_settings_window_changes_everything(ui):
    ui.show_settings()
    settings, before = ui.settings, Settings()
    sliders = [(w, r) for w, r in ui.popup.hit_boxes() if isinstance(w, Slider)]
    assert len(sliders) == 3
    for slider, rect in sliders:
        ui.click(rect.midleft)
        assert slider.get() == 0
        ui.drag((rect.right + 40, rect.y - 30))            # dragging may leave the slider
        assert slider.get() == 1
        ui.release()
        ui.drag(rect.midleft)
        assert slider.get() == 1
    for option in (MENU_SIZES, AUTOSAVE_CHOICES):
        seen = set()
        for _ in option:
            seen.add((settings.menu_size, settings.autosave))
            press(ui, next(w.text() for w, _ in ui.popup.hit_boxes()
                           if isinstance(w, Button) and callable(w.text)
                           and w.text().startswith("Menu" if option is MENU_SIZES else "Save")))
        assert len(seen) == len(option)
    assert (settings.menu_size, settings.autosave) == (before.menu_size, before.autosave)
    press(ui, "Done")
    assert ui.popup is None


# Title and pause

def test_nothing_moves_on_the_title_screen(make_app, tmp_path):
    app = make_app(title=True)
    run(app, 0.3)
    assert app.ui.on_title and app.sim.ticks == 0
    assert not (tmp_path / "farm.json").exists()
    app.handle_key(pygame.K_ESCAPE)
    app.handle_key(pygame.K_1)
    assert app.ui.on_title and app.ui.menu is None
    press(app.ui, "Start farming")
    run(app, 0.3)
    assert not app.ui.popup and app.sim.ticks > 0
    assert (tmp_path / "farm.json").exists()


def test_escape_pauses_and_resumes(make_app):
    app = make_app()
    app.ui.open("Seeds")
    app.ui.tools.pick(Tool.CLEAR)
    for expected in ((None, True), (None, False), ("pause", False)):
        app.handle_key(pygame.K_ESCAPE)
        assert ("pause" if app.ui.paused else None, app.ui.menu is not None) == expected
    ticks = app.sim.ticks
    run(app, 0.25)
    assert app.sim.ticks == ticks
    app.handle_key(pygame.K_ESCAPE)
    run(app, 0.25)
    assert not app.ui.paused and app.sim.ticks > ticks


def test_time_on_the_title_screen_counts_as_away(make_app):
    app = make_app()
    app.sim.world.set_plot(18, 20, "carrot")
    app.ui.show_pause()
    press(app.ui, "Title screen")
    assert app.ui.on_title and app.away_since == pytest.approx(time.time(), abs=2)
    app.away_since -= 3600
    ticks = app.sim.ticks
    press(app.ui, "Continue")
    assert app.sim.ticks > ticks + 3000 * 20
    assert app.ui.popup and not app.ui.paused              # the "while you were away" window
    assert app.away_since is None
    app.ui.update(0)
    assert not app.ui.hud.toasts                           # that window says it all


def test_quitting_from_the_title_keeps_the_time_away(make_app, tmp_path):
    first = make_app()
    run(first)
    data = json.loads((tmp_path / "farm.json").read_text())
    data["saved_at"] -= 7200
    (tmp_path / "farm.json").write_text(json.dumps(data))
    second = make_app(title=True)
    run(second)
    assert json.loads((tmp_path / "farm.json").read_text())["saved_at"] == data["saved_at"]
    third = make_app()
    assert third.ui.popup and third.sim.ticks > 7000 * 20


def test_new_farm_keeps_the_old_one(make_app, tmp_path):
    app = make_app()
    app.sim.economy.gold = 777
    run(app)
    app.to_title()
    press(app.ui, "New farm")
    press(app.ui, "Cancel")
    assert app.ui.popup.is_title and app.sim.economy.gold == 777
    press(app.ui, "New farm")
    press(app.ui, "New farm")
    assert not app.ui.popup and app.sim.economy.gold == Simulation().economy.gold
    old, = (tmp_path / "old_farms").iterdir()
    assert SaveStore(old).load()[0].sim.economy.gold == 777
    assert SaveStore(tmp_path).load()[0].sim.economy.gold == app.sim.economy.gold
    run(app)
    assert app.sim.ticks > 0


def test_failed_move_changes_nothing(make_app, tmp_path, monkeypatch):
    app = make_app()
    app.sim.economy.gold = 777
    app.save()
    app.save_in = 0
    app.store.backups[0].write_text("a backup")
    app.to_title()
    real = os.rename

    def rename(a, b):
        if Path(a).name.startswith("farm.backup") and "old_farms" in str(b):
            raise PermissionError("busy")
        real(a, b)
    monkeypatch.setattr(os, "rename", rename)
    app.new_farm()
    assert app.ui.popup.is_title and app.ui.popup.message
    assert (tmp_path / "farm.json").exists() and app.store.backups[0].exists()
    assert not list((tmp_path / "old_farms").iterdir())
    app.play()
    assert app.sim.economy.gold == 777


def test_failed_save_does_not_leave_for_the_title(make_app, monkeypatch):
    app = make_app()

    def fail(*_):
        raise OSError("disk full")
    monkeypatch.setattr(app.store, "save", fail)
    app.ui.show_pause()
    app.to_title()
    assert not app.ui.popup and app.ui.hud.toasts


# Layout

def popups(ui):
    ui.show_title(True, "Could not move the old farm, so nothing was changed.")
    yield
    for show in (ui.ask_new_farm, ui.show_pause, ui.show_settings):
        ui.close_popups()
        show()
        yield
    for tab in TABS:
        ui.close_popups()
        ui.show_guide()
        ui.popup.show(tab)
        yield


@pytest.mark.parametrize("size", SIZES)
def test_popups_fit_and_never_overlap(ui, size):
    ui.resize(size)
    font = ui.skin.font
    for _ in popups(ui):
        popup = ui.popup
        assert pygame.Rect((0, 0), size).contains(popup.rect)
        found = list(popup.hit_boxes())
        for i, (a, rect_a) in enumerate(found):
            assert popup.rect.contains(rect_a)
            assert not any(rect_a.colliderect(rect_b) for _, rect_b in found[i + 1:])
            if isinstance(a, Button) and not a.image:
                text = a.text() if callable(a.text) else a.text
                assert font.width(text) <= a.rect.width - 4, text
        for box in (c for c in popup.children if isinstance(c, ScrollList)):
            for row in box.rows:
                right_of = {}
                for label in (c for c in row.children if isinstance(c, Label)):
                    text = label.text() if callable(label.text) else label.text
                    width = max(font.width(line) for line in text.split("\n"))
                    left = label.offset[0] if label.right is None else label.right - width
                    assert 0 <= left and left + width <= box.view.width, text
                    assert left >= right_of.get(label.offset[1], 0), text
                    right_of[label.offset[1]] = left + width + 2
        ui.draw(pygame.Surface(size), popup.rect.center, None)


@pytest.mark.parametrize("size", SIZES)
def test_hint_card_is_clear_of_everything(ui, size):
    ui.resize(size)
    ui.sim.economy.gold = 500
    for item_id in ui.sim.economy.items:
        ui.sim.economy.storage.add(item_id, 5)
    for menu in (None, "Seeds", "Shop", "Game"):
        ui.menu = menu
        ui.hud.refresh()
        for step in range(len(ui.hint_card.hints.cards)):
            ui.hint_card.hints.step = step
            ui.update(0)
            card = ui.hint_card
            assert ui.hint_shown and card in ui.layers
            others = [ui.toolbar.rect, *(c.rect for c in ui.hud.children)]
            others += [ui.menus[menu].rect] if menu else []
            assert card.rect.collidelist(others) == -1
            for label in (c for c in card.children if isinstance(c, Label)):
                assert all(ui.skin.font.width(line) <= card.rect.width - 2 * card.PAD
                           for line in label.text.split("\n"))


@pytest.mark.parametrize("size", SIZES)
def test_menus_follow_the_screen_size(ui, size):
    ui.menus["Fellas"].select(ui.sim.fellas[1].id)
    ui.open("Fellas")
    ui.resize(size)
    ui.update(0)
    assert ui.menu == "Fellas" and ui.menus["Fellas"].selected == ui.sim.fellas[1].id
    assert ui.hud.auto_button.rect.bottomright == (size[0] - 4, size[1] - 4)
    assert ui.toolbar.rect.bottom == size[1] - 4
    ui.click(ui.toolbar.children[0].rect.center)
    assert ui.menu == "Seeds"


def test_menu_scale():
    assert ui_layout((1920, 1080), 0) == (4, (480, 270))
    assert ui_layout((1920, 1080), 1) == (3, (640, 360))
    assert ui_layout((1920, 1080), 2) == (2, (960, 540))
    assert ui_layout((1280, 720), 2) == (1, (960, 540))
    assert ui_layout((500, 300), 2) == (1, (480, 270))     # no room: stays as it is


@pytest.mark.parametrize("window", [(1920, 1080), (1280, 720), (1700, 900)])
@pytest.mark.parametrize("smaller", [0, 1, 2])
def test_mouse_in_menu_pixels(window, smaller):
    _, rect = fit(window)
    scale, size = ui_layout(window, smaller)
    assert window_to_ui(rect.topleft, window, smaller) == (0, 0)
    assert window_to_ui((rect.x + 7 * scale, rect.y + 5 * scale), window, smaller) == (7, 5)
    x, y = window_to_ui((rect.right - 1, rect.bottom - 1), window, smaller) or size
    assert size[0] - 1 <= x and size[1] - 1 <= y
    assert window_to_ui((rect.right + 1, rect.y), window, smaller) is None
    assert window_to_ui((rect.x, rect.y - 1), window, smaller) is None


def test_smaller_menus_show_the_whole_picture(make_app):
    app = make_app()
    app.window.size = (1920, 1080)
    app.settings.menu_size = "Medium"
    app.ui.show_settings()
    run(app)
    image = app.menus_image
    assert image.get_size() == app.ui.size == (640, 360)
    copy = pygame.Surface(image.get_size(), pygame.SRCALPHA)
    for part in busy_parts(image):
        copy.blit(image.subsurface(part), part, special_flags=pygame.BLEND_RGBA_ADD)
    assert pygame.image.tobytes(copy, "RGBA") == pygame.image.tobytes(image, "RGBA")
    app.settings.menu_size = "Large"
    run(app)
    assert app.menus_image is None and app.ui.size == INTERNAL_SIZE


# Guide

def test_guide_lists_every_crop_recipe_and_fella(ui):
    ui.show_guide()
    guide, sim = ui.popup, ui.sim

    def words():
        return " | ".join(c.text for row in guide.list.rows for c in row.children
                          if isinstance(c, Label) and isinstance(c.text, str))
    for crop in sim.world.crops.values():
        assert crop.name in words() and f"{crop.sell_price} gold" in words()
    press(ui, "Recipes")
    for kind in sim.world.building_types.values():
        for recipe in kind.recipes:
            if not recipe.get("fella"):
                assert kind.name in words()
                for item_id, n in (*recipe["in"].items(), *recipe["out"].items()):
                    assert f"{n} {sim.economy.items[item_id].name}" in words()
    press(ui, "Fellas")
    assert all(kind.name in words() for kind in sim.fella_types.values())
    press(ui, "Controls")
    assert len(guide.list.rows) > 5


# Hints

def test_five_hints_in_the_planned_order():
    assert [h.counter for h in load_hints()] == ["plots_marked", "jobs_changed", "sell_buttons",
                                                 "land_bought", "products_made"]


def test_hints_follow_what_the_player_does(ui):
    hints, sim = ui.hint_card.hints, ui.sim
    assert hints.current.title == "Plant something"
    ui.tools.pick(Tool.SEED, "carrot")
    owned = [t for t in sim.world.tiles if t.owned and t.occupant is None][:3]
    assert all(isinstance(tile, Tile) and ui.tools.use(tile) for tile in owned)
    assert hints.current.counter == "jobs_changed"
    ui.open("Fellas")
    ui.update(0)
    jobs = ui.menus["Fellas"].jobs
    job = next(iter(jobs.rows[0].hit_boxes()))[0]
    ui.click(job.rect.center)
    assert hints.current.counter == "sell_buttons"
    ui.click(ui.hud.auto_button.rect.center)
    assert hints.current is None                           # land comes once there is gold for it
    sim.economy.gold = 40
    assert hints.current.counter == "land_bought"
    sim.economy.gold = 0
    assert hints.current.counter == "land_bought"
    ui.update(0)
    press(ui, "Got it")
    sim.economy.gold = 100
    assert hints.current.counter == "products_made"
    hints.skip()
    ui.update(0)
    assert hints.current is None and not ui.hint_shown


def test_hints_can_be_turned_off(ui):
    ui.settings.hints = False
    ui.update(0)
    assert not ui.hint_shown


def test_hint_progress_is_saved(make_app):
    app = make_app()
    app.hints.step = 3
    app.save()
    assert make_app().hints.step == 3


def test_tutorial_can_be_restarted(ui):
    hints, count = ui.hint_card.hints, ui.sim.progress.add
    for hint in hints.cards:
        count(hint.counter, 500)                           # a farm that has done it all
    ui.sim.economy.gold = 1000
    ui.settings.hints = False
    ui.update(0)
    assert hints.current is None
    ui.show_settings()
    press(ui, "Restart tutorial")
    ui.close_popup()
    ui.update(0)
    assert ui.settings.hints and ui.hint_shown
    seen = []
    for hint in hints.cards[:-1]:
        assert hints.current is hint
        seen.append(hint.title)
        count(hint.counter, hint.goal)
    count("products_made", 9)                              # the mill just keeps going
    assert hints.current is hints.cards[-1] and len(seen) == 4
    hints.skip()
    assert hints.current is None


def test_restarted_tutorial_is_saved(make_app):
    app = make_app()
    app.sim.progress.add("plots_marked", 10)
    app.sim.progress.add("jobs_changed", 7)
    app.hints.restart()
    app.sim.progress.add("plots_marked", 3)
    assert app.hints.current.counter == "jobs_changed"
    app.save()
    again = make_app()
    assert again.hints.step == 1 and again.hints.current.counter == "jobs_changed"
    again.sim.progress.add("jobs_changed", 1)
    assert again.hints.step == 1 and again.hints.current.counter == "sell_buttons"


def test_farms_from_before_the_tutorial_skip_it():
    sim = Simulation()
    assert Hints(sim).step == 0
    sim.progress.add("harvested", EXPERIENCED)
    assert Hints(sim).current is None


# Sounds

@pytest.fixture
def audio(monkeypatch):
    pygame.mixer.quit()
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")         # plays into nothing
    audio = Audio(Settings(master=0.5, music=0.5, sfx=0.4))
    assert audio.on
    yield audio
    audio.stop()
    pygame.mixer.quit()


def test_every_sound_the_game_asks_for_exists(audio):
    asked = {"plant", "harvest", "build", "demolish", "fella"}             # Simulation.events
    for path in (Path(__file__).parents[1] / "game").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for call in re.findall(r"(?:sound|audio\.play)\(([^)]*)\)", text):
            asked |= set(re.findall(r'"(\w+)"', call))
        for name in re.findall(r'events\.append\(\("(\w+)"', text):
            assert name in asked, name
    assert {"click", "nope", "coin", "goal"} <= asked
    assert asked == set(audio.effects)
    assert len(audio.effects["harvest"]) == len(audio.effects["plant"]) == 3


def test_volume_buses(audio):
    settings = audio.settings
    assert audio.play("goal")
    assert audio.effects["goal"][0].get_volume() == pytest.approx(0.2, abs=0.01)
    settings.sfx = 0
    assert not audio.play("build")
    audio.update(FADE_SECONDS, night=False)
    day, night = (audio.songs[name] for name in SONGS)
    assert day.get_volume() == pytest.approx(0.25, abs=0.01) and night.get_volume() == 0
    audio.update(FADE_SECONDS / 2, night=True)
    assert day.get_volume() == pytest.approx(night.get_volume(), abs=0.01) and night.get_volume() > 0
    audio.update(FADE_SECONDS, night=True)
    assert day.get_volume() == 0
    settings.master = 0
    audio.update(0, night=True)
    assert night.get_volume() == 0


def test_repeated_sounds_are_spaced_out(audio):
    assert audio.play("coin")
    assert not audio.play("coin")
    assert audio.play("harvest")


def test_songs_loop_without_a_gap(audio):
    """Notes ring over the seam, so the end is as loud as any other moment."""
    for name in SONGS:
        samples = memoryview(audio.songs[name].get_raw()).cast("h")
        rate = pygame.mixer.get_init()[0] * pygame.mixer.get_init()[2]

        def loudness(part):
            return (sum(v * v for v in part[::7]) / len(part[::7])) ** 0.5
        whole, edge = loudness(samples[::11]), rate // 4
        assert loudness(samples[-edge:]) > whole * 0.25 and loudness(samples[:edge]) > whole * 0.25
        steps = [abs(samples[i + 2] - samples[i]) for i in range(0, 200000, 2)]
        assert abs(samples[-2] - samples[0]) <= max(steps)     # and no click


def test_no_sound_device_is_fine(monkeypatch):
    pygame.mixer.quit()
    monkeypatch.setattr(pygame.mixer, "init", lambda *a: (_ for _ in ()).throw(pygame.error("none")))
    audio = Audio(Settings())
    assert not audio.on and not audio.play("click")
    audio.update(1, night=True)
    audio.stop()


def test_events_reach_the_sounds():
    sim, heard = Simulation(), []
    particles = Particles(sim, heard.append)
    sim.economy.gold = 500
    sim.world.set_plot(18, 20, "carrot")
    spot = next(t for t in sim.world.tiles if not sim.why_not_build("bench", t.x, t.y))
    assert sim.build("bench", spot.x, spot.y)
    assert sim.demolish(sim.world.building_at(spot.x, spot.y).id)
    for _ in range(20 * 120):
        sim.tick()
        particles.update(0.05)
    assert heard[:2] == ["build", "demolish"] and {"plant", "harvest"} <= set(heard)


def test_clicks_are_heard(ui):
    heard = []
    ui.sound = heard.append
    ui.click(ui.toolbar.children[0].rect.center)
    ui.click(ui.hud.sell_button.rect.center)               # nothing to sell yet
    ui.click(ui.menus["Seeds"].rect.move(3, 3).topleft)    # an empty corner of the menu
    assert heard == ["click", "nope"]


def test_rows_of_the_guide_are_not_buttons(ui):
    ui.show_guide()
    assert not any(isinstance(w, Row) for w, _ in ui.popup.hit_boxes())
