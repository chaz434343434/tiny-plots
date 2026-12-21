"""The shortcuts that make big farms fast must give the same results as the long way."""

import random
import subprocess
import sys
from pathlib import Path

import pygame
import pytest

from game.core.pathfind import Pathfinder, find_path
from game.core.sim import Simulation
from game.core.tasks import FARM_TASKS, JOBS, Task, TaskType
from game.core.world import World
from game.render.camera import Camera
from game.render.daylight import sun_shear
from game.render.palette import VOID
from game.render.renderer import Renderer
from game.render.viewport import INTERNAL_SIZE, fit, present
from game.render.world_view import REVEAL_SECONDS, WorldView, load_item_sprites
from game.stress import FELLAS, PLOTS, stress_farm

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def items():
    return load_item_sprites(Simulation().economy.items)


@pytest.fixture
def farm():
    sim = stress_farm(12, 500)
    for _ in range(600):
        sim.tick()
    return sim


def test_stress_farm_is_as_big_as_promised():
    sim = stress_farm()
    assert len(sim.fellas) == FELLAS == 50 and len(sim.world.plots) == PLOTS == 1000
    assert len({b.type.id for b in sim.world.buildings.values()}) == len(sim.world.building_types)
    for _ in range(400):
        sim.tick()
    assert sim.progress.counters["harvested"] + len(sim.world.planted) > 100


# The kept picture of the ground

def picture(view, camera, sim):
    renderer, surface = Renderer(camera), pygame.Surface(INTERNAL_SIZE)
    surface.fill(VOID)
    view.queue(renderer)
    renderer.flush(surface)
    return pygame.image.tobytes(surface, "RGB")


def same_as_fresh(view, camera, sim, items):
    fresh = WorldView(sim.world, items, sim.production)
    fresh.seconds, fresh.sun, fresh.still = view.seconds, view.sun, view.still
    fresh.reveals, fresh.known_owned = dict(view.reveals), list(view.known_owned)
    return picture(view, camera, sim) == picture(fresh, camera, sim)


@pytest.mark.parametrize("zoom", [1, 2, 4])
def test_kept_picture_never_goes_stale(farm, items, zoom):
    """Play, move, turn and change things; it must always look like a freshly drawn one."""
    rng, world = random.Random(zoom), farm.world
    view, camera = WorldView(world, items, farm.production), Camera(320, 320, zoom)
    view.sun = sun_shear(0.3)
    for step in range(60):
        for _ in range(rng.randint(1, 8)):
            farm.tick()
        view.update(rng.uniform(0.01, 0.4))
        camera.pan(rng.randint(-40, 40), rng.randint(-40, 40))
        camera.clamp(view.bounds)
        tile = view.tile_at(camera, (rng.randrange(480), rng.randrange(270)))
        what = step % 12
        if what == 3 and tile and tile.planned:
            world.clear_plot(tile.x, tile.y)
        elif what == 5 and tile and tile.planned:
            world.harvest(tile.x, tile.y, force=True)
        elif what == 7 and tile and tile.occupant:
            world.remove_building(tile.occupant)
        elif what == 8 and tile:
            world.set_plot(tile.x, tile.y, "pumpkin")
            world.plant(tile.x, tile.y, "pumpkin")
        elif what == 9:
            camera.rotate(rng.choice((-1, 1, 5)))
        elif what == 10:
            view.sun = sun_shear(rng.random())
        elif what == 11:
            camera.step_zoom(rng.choice((-1, 1)))
        assert same_as_fresh(view, camera, farm, items), step


def test_new_land_is_revealed_in_the_kept_picture(items):
    sim = Simulation()
    view, camera = WorldView(sim.world, items, sim.production), Camera(320, 320, 2)
    view.poll_seconds = 0.05
    view.update(0)
    before = picture(view, camera, sim)
    sim.economy.gold = 10**6
    assert sim.buy_land(16, 20)
    looks = set()
    for _ in range(int(REVEAL_SECONDS * 60) + 6):
        view.update(1 / 60)
        if view.reveals:                       # afterwards it may lag by poll_seconds again
            assert same_as_fresh(view, camera, sim, items)
        looks.add(picture(view, camera, sim))
    assert not view.reveals and len(looks) > 6     # it starts as dark as the locked land
    view.update(2 * view.poll_seconds)
    assert picture(view, camera, sim) != before
    assert same_as_fresh(view, camera, sim, items)


def test_nothing_is_rebuilt_while_the_view_rests(farm, items):
    view, camera = WorldView(farm.world, items, farm.production), Camera(320, 320, 2)
    picture(view, camera, farm)
    for _ in range(100):
        farm.tick()
        view.update(0.05)
        picture(view, camera, farm)
    assert view.scene.rebuilds == 1
    camera.pan(10, 10)                         # stays inside the margin
    picture(view, camera, farm)
    assert view.scene.rebuilds == 1


def test_crops_are_looked_at_only_so_often(farm, items):
    view, camera = WorldView(farm.world, items, farm.production), Camera(320, 320, 2)
    view.poll_seconds = 0.05
    picture(view, camera, farm)
    plot = next(p for p in view.scene.plots if p.crop is not None)
    farm.world.clear_plot(plot.tile.x, plot.tile.y)
    view.update(0.02)
    picture(view, camera, farm)
    assert plot.crop is not None
    view.update(0.04)
    picture(view, camera, farm)
    assert plot.crop is None


# The job board

def test_scan_agrees_with_is_valid(farm):
    farm.economy.gold = 3                      # some seeds are too expensive now
    for _ in range(12):
        for _ in range(37):
            farm.tick()
        farm.board.scan()
        board, world = farm.board, farm.world
        slow = [Task(kind, x, y) for x, y in world.plots for kind in FARM_TASKS]
        slow = [task for task in slow if board.is_valid(task)]
        assert [t for t in board.tasks if t.type in FARM_TASKS] == slow
        assert all(board.is_valid(task) for task in board.tasks)


def test_fellas_pick_the_same_job_as_with_sorting(farm):
    rng, board = random.Random(4), farm.board
    chosen = 0
    for _ in range(150):
        farm.tick()
        fella = rng.choice(farm.fellas)
        if fella.task or fella.carrying.total:
            continue
        fella.priority = rng.sample(list(JOBS), len(JOBS))
        kinds = set(rng.sample(list(JOBS), rng.randint(0, len(JOBS))))
        rank = {kind: i for i, kind in enumerate(fella.priority) if kind in kinds}
        options = [t for t in board.open_tasks() if t.type in rank and t not in fella.unreachable]
        options.sort(key=lambda t: (rank[t.type],
                                    abs(t.x - fella.cell[0]) + abs(t.y - fella.cell[1])))
        expected = next((t for t in options if board.is_valid(t)), None)
        assert fella._claim_nearest(board, kinds) == (expected is not None)
        assert fella.task == expected
        chosen += expected is not None
        fella.drop_task(board)
    assert chosen > 10


def test_jobs_that_are_gone_are_passed_over():
    sim = Simulation()
    for x in (18, 19, 20):
        sim.world.set_plot(x, 20, "carrot")
    sim.board.scan()
    fella = sim.fellas[0]
    fella.cell = (18, 20)
    sim.world.clear_plot(18, 20)               # after the scan
    assert fella._claim_nearest(sim.board, {TaskType.PLANT})
    assert fella.task.cell == (19, 20)


# Paths

def test_paths_agree_with_a_plain_search():
    rng = random.Random(7)
    world = World(start_size=16)
    paths = Pathfinder(world)
    owned = [t for t in world.tiles if t.owned]
    blocked = 0
    for round_ in range(12):
        for tile in rng.sample(owned, 14):
            world.set_occupant(tile.x, tile.y, None if tile.occupant else "wall")
        for _ in range(40):
            start, *goals = [(t.x, t.y) for t in rng.sample(owned, rng.randint(2, 5))]
            expected = find_path(world, start, *goals)
            assert paths.path(start, *goals) == expected
            blocked += expected is None
    assert blocked > 20


def test_fenced_off_plots_do_not_cause_long_searches(monkeypatch):
    world = World(start_size=20)
    for i in range(20):
        world.set_occupant(20, 10 + i, "wall")
    searches = []
    monkeypatch.setattr("game.core.pathfind.find_path",
                        lambda *args: searches.append(args) or find_path(*args))
    paths = Pathfinder(world)
    assert all(paths.path((12, 12), (25, y)) is None for y in range(10, 30))
    assert not searches
    assert paths.path((12, 12), (13, 12)) == [(13, 12)] and len(searches) == 1


# The window

@pytest.mark.parametrize("size", [(1920, 1080), (1366, 768), (480, 270), (400, 200)])
@pytest.mark.parametrize("depth", [32, 24])
def test_present_in_any_window(size, depth):
    internal, window = pygame.Surface(INTERNAL_SIZE), pygame.Surface(size, depth=depth)
    internal.fill((10, 200, 30))
    internal.fill((200, 10, 30), (0, 0, 9, 9))
    window.fill((255, 255, 255))
    present(internal, window, (1, 2, 3))
    scale, rect = fit(size)
    expected = pygame.Surface(size, depth=depth)
    expected.fill((1, 2, 3))
    expected.blit(pygame.transform.scale_by(internal, scale), rect)
    assert pygame.image.tobytes(window, "RGB") == pygame.image.tobytes(expected, "RGB")


def test_stress_mode_runs_hidden():
    done = subprocess.run([sys.executable, "main.py", "--stress", "--smoke", "1"], cwd=ROOT,
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "50 fellas, 1000 plots" in done.stdout
