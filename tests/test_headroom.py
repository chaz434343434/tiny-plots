"""On the desktop the window ends right above the farm: nothing may stick out of it there."""

import pygame
import pytest

from game import desktop
from game.app import App
from game.core.fella import FellaState
from game.core.tasks import Task, TaskType
from game.render.stack import ANGLE_STEPS


def highest_point(app) -> float:
    """Top of everything queued to be drawn, in pixels of the screen (0 is its top edge)."""
    renderer, camera = app.renderer, app.camera
    ox, oy = camera.view_to_screen(0, 0)
    top = float("inf")
    for _, _, x, y, sprite, angle, lean, flip, lift, wave in renderer.queue:
        image, px, py = sprite.bake(angle + camera.degrees, camera.zoom, lean, flip, wave)
        here = y * camera.zoom * desktop.TILT - py - lift * camera.zoom + oy
        if here < top:
            top, highest = here, (sprite, x, y, lift, image.get_height())
    return top


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(desktop, "work_areas", lambda: [pygame.Rect(0, 0, 1920, 1032)])
    monkeypatch.setattr(desktop, "cursor", lambda: (0, 0))
    monkeypatch.setattr(pygame.mouse, "get_focused", lambda: False)
    app = App(hidden=True, on_desktop=True)
    app.settings.hints = False
    yield app
    app.close()


@pytest.mark.parametrize("turn", range(0, ANGLE_STEPS, 2))
def test_a_full_load_with_a_bubble_fits_above_the_top_row(app, turn):
    sim = app.sim
    owned = [t for t in sim.world.tiles if t.owned]
    sim.fellas.clear()
    for tile in owned:                        # a busy fella with full hands on every tile
        fella = sim.add_fella("Busy", (tile.x, tile.y))
        for _ in range(sim.rules.carry_limit):
            fella.carrying.add("wheat")
        fella.task, fella.state = Task(TaskType.HARVEST, tile.x, tile.y), FellaState.WORK
    app.camera.rotate(turn)
    app.framed = ()                           # framed at once, not gliding there
    app.camera.pan(0, -10_000)                # as far up as it goes, if it does not all fit
    app.running = True
    app.run(0.1)
    for fella in sim.fellas:
        fella.state = FellaState.WORK          # the run may have changed what they do
    app.view.queue(app.renderer)
    app.fella_view.queue(app.renderer, 1.0)
    assert highest_point(app) >= 0
    app.renderer.queue.clear()
