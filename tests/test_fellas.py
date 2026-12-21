from collections import deque
from random import Random

import pytest

from game.core.fella import FellaState
from game.core.pathfind import Pathfinder, find_path
from game.core.sim import Simulation
from game.core.tasks import Task, TaskBoard, TaskType
from game.core.world import World

PLANT, WATER, WEED, HARVEST = TaskType.PLANT, TaskType.WATER, TaskType.WEED, TaskType.HARVEST


def shortest(world, start, goal):
    """Plain breadth-first search, to check A* against."""
    seen, queue = {start: 0}, deque([start])
    while queue:
        cell = queue.popleft()
        for t in world.neighbors(*cell):
            if (t.x, t.y) not in seen and world.is_walkable(t.x, t.y):
                seen[t.x, t.y] = seen[cell] + 1
                queue.append((t.x, t.y))
    return seen.get(goal)


# Paths

def test_astar_matches_breadth_first_search_on_random_maps():
    rng = Random(3)
    blocked = 0
    for _ in range(150):
        world = World(10, 10, start_size=10)
        for tile in world.tiles:
            if rng.random() < 0.33:
                world.set_occupant(tile.x, tile.y, "wall")
        start, goal = [(rng.randrange(10), rng.randrange(10)) for _ in range(2)]
        path, best = find_path(world, start, goal), shortest(world, start, goal)
        if best is None:
            assert path is None
            blocked += 1
            continue
        assert len(path) == best
        for (ax, ay), (bx, by) in zip([start, *path], path):
            assert abs(ax - bx) + abs(ay - by) == 1 and world.is_walkable(bx, by)
        assert not path or path[-1] == goal
    assert 10 < blocked < 140          # both cases were really tested


def test_paths_stay_on_owned_land():
    assert find_path(World(), (17, 17), (16, 17)) is None


def test_path_cache_updates_when_a_building_appears():
    world = World()
    paths = Pathfinder(world)
    first = paths.path((17, 17), (19, 17))
    assert first == [(18, 17), (19, 17)]
    first.clear()                       # callers may change their copy
    assert len(paths.path((17, 17), (19, 17))) == 2
    world.set_occupant(18, 17, "crate")
    assert len(paths.path((17, 17), (19, 17))) == 4


# The board

def board_with_plots(*cells):
    world = World()
    for cell in cells:
        world.set_plot(*cell, "carrot")
    board = TaskBoard(world)
    board.scan()
    return world, board


def test_scan_finds_what_each_plot_needs():
    cell = (18, 18)
    world, board = board_with_plots(cell)

    def kinds():
        board.scan()
        return [t.type for t in board.tasks]

    assert kinds() == [PLANT]
    world.plant(*cell, "carrot")
    assert kinds() == [WATER]
    crop = world.get(*cell).crop
    crop.weeds = True
    assert kinds() == [WEED]
    crop.weeds = False
    world.water(*cell)
    assert kinds() == []
    crop.progress = crop.type.grow_ticks
    assert kinds() == [HARVEST]
    world.harvest(*cell)
    assert kinds() == [PLANT]           # replants the same crop
    world.clear_plot(*cell)
    assert kinds() == []


def test_claim_and_release():
    _, board = board_with_plots((18, 18), (19, 18))
    task, other = board.open_tasks()
    assert board.claim(task, 0)
    assert not board.claim(task, 1) and not board.claim(task, 0)
    assert board.open_tasks() == [other]
    board.release(task, 1)              # not the holder
    assert not board.claim(task, 1)
    board.release(task, 0)
    assert board.claim(task, 1)
    board.complete(task, 1)
    assert task not in board.tasks and not board.claims


def test_stale_task_cannot_be_claimed():
    world, board = board_with_plots((18, 18))
    task = board.open_tasks()[0]
    world.clear_plot(18, 18)
    assert not board.claim(task, 0)


def test_one_claim_covers_the_whole_tile():
    world, board = board_with_plots((18, 18))
    assert board.claim(Task(PLANT, 18, 18), 0)
    board.tasks[Task(HARVEST, 18, 18)] = None
    world.plant(18, 18, "carrot")
    world.get(18, 18).crop.progress = 10**6
    assert not board.claim(Task(HARVEST, 18, 18), 1)


# Fellas

def lone_sim(cell=(17, 17)):
    sim = Simulation(starter_buildings=False)
    sim.fellas.clear()
    return sim, sim.add_fella("Test", cell)


def run_until(sim, condition, limit=2000):
    for _ in range(limit):
        if condition():
            return
        sim.tick()
    pytest.fail("condition never became true")


def test_fella_goes_and_plants():
    sim, fella = lone_sim()
    sim.world.set_plot(20, 19, "wheat")
    run_until(sim, lambda: sim.world.get(20, 19).crop)
    assert fella.cell == (20, 19) and fella.xp[PLANT] == 1 and not sim.board.claims


@pytest.mark.parametrize("state", [FellaState.PATHFIND, FellaState.WALK, FellaState.WORK])
def test_removed_target_releases_the_task(state):
    sim, fella = lone_sim()
    sim.world.set_plot(22, 22, "carrot")
    run_until(sim, lambda: fella.state is state)
    if state is FellaState.WALK:
        for _ in range(3):              # stop somewhere between two tiles
            sim.tick()
    sim.world.clear_plot(22, 22)
    sim.tick()
    assert fella.task is None and not sim.board.claims
    sim.world.set_plot(17, 20, "carrot")
    run_until(sim, lambda: sim.world.get(17, 20).crop)


def test_disabling_a_task_stops_it():
    sim, fella = lone_sim()
    sim.world.set_plot(22, 22, "carrot")
    run_until(sim, lambda: fella.state is FellaState.WALK)
    fella.enabled.discard(PLANT)
    for _ in range(200):
        sim.tick()
    assert fella.task is None and not sim.board.claims and not sim.world.planted


def test_new_building_on_the_way_is_walked_around():
    sim, fella = lone_sim()
    sim.world.set_plot(22, 17, "carrot")
    run_until(sim, lambda: fella.state is FellaState.WALK and fella.x > 17.3)
    sim.world.set_occupant(18, 17, "crate")
    seen = set()
    while not sim.world.planted:
        sim.tick()
        seen.add(fella.cell)
        moved = abs(fella.x - fella.last_x) + abs(fella.y - fella.last_y)
        assert moved < 3 / 20 + 1e-6                       # no jumps
        assert sim.ticks < 2000
    assert (18, 17) not in seen


def test_walled_off_plot_is_skipped_until_it_opens():
    sim, fella = lone_sim()
    sim.world.set_plot(22, 22, "carrot")
    for wall in ((21, 22), (22, 21)):
        sim.world.set_occupant(*wall, "wall")
    sim.world.set_plot(17, 22, "carrot")
    run_until(sim, lambda: sim.world.get(17, 22).crop)
    assert sim.world.get(22, 22).crop is None
    sim.world.set_occupant(21, 22, None)
    run_until(sim, lambda: sim.world.get(22, 22).crop)


def test_priority_beats_distance_and_distance_breaks_ties():
    sim, fella = lone_sim()
    sim.world.plant(18, 17, "carrot")                      # near, thirsty
    for x in (20, 22):
        sim.world.set_plot(x, 22, "carrot")                # far, needs planting
    fella.priority = [PLANT, WATER]
    run_until(sim, lambda: fella.task)
    assert fella.task == Task(PLANT, 20, 22)
    fella.drop_task(sim.board)
    fella.priority = [WATER, PLANT]
    run_until(sim, lambda: fella.task)
    assert fella.task == Task(WATER, 18, 17)


def test_skills_level_up_and_speed_up_work():
    _, fella = lone_sim()
    levels = []
    for xp in (0, 4, 5, 14, 15, 10**6):
        fella.xp[WATER] = xp
        levels.append(fella.level(WATER))
    assert levels == [0, 0, 1, 1, 2, 10]
    assert fella.work_speed(WATER) == pytest.approx(2.0) and fella.work_speed(WEED) == 1


def test_farm_runs_itself_for_ten_minutes():
    """The Phase 5 acceptance check: 2 fellas, 12 plots, nobody stuck, no shared tiles."""
    sim = Simulation()
    crops = list(sim.world.crops)
    for i in range(12):
        sim.world.set_plot(17 + i % 6, 18 + i // 6 * 2, crops[i % 3])
    assert len(sim.fellas) == 2
    last_job = [0, 0]
    jobs = [0, 0]
    for tick in range(10 * 60 * 20):
        sim.tick()
        held = {f.task.cell: (f.task, f.id) for f in sim.fellas
                if f.task and not f.task.deliver}
        assert held == sim.board.claims                    # no doubles, no leaks
        assert len(held) == sum(f.task is not None and not f.task.deliver for f in sim.fellas)
        for f in sim.fellas:
            done = sum(f.xp.values())
            if done != jobs[f.id]:
                jobs[f.id], last_job[f.id] = done, tick
            assert tick - last_job[f.id] < 45 * 20, f"{f.name} is stuck"
            assert sim.world.is_walkable(*f.cell)
    print(jobs, sim.harvested)
    assert all(sim.harvested[c] >= 10 for c in crops[:3])
