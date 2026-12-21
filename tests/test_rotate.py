"""Rotating buildings and decorations."""

import json

import pygame
import pytest

from game.app import App
from game.core.buildings import Building
from game.core.save import dump, restore
from game.core.sim import Simulation
from game.render.stack import StackSprite
from game.ui.tools import Tool, WorldTools


@pytest.fixture
def sim():
    sim = Simulation()
    sim.economy.gold = 5000
    sim.fellas.clear()                         # nobody in the way
    return sim


def last(sim):
    return list(sim.world.buildings.values())[-1]


def occupied(sim, building):
    return {(t.x, t.y) for t in sim.world.tiles if t.occupant == building.id}


def test_a_turned_building_takes_the_turned_tiles(sim):
    assert sim.build("bench", 20, 20, turns=1)
    bench = last(sim)
    assert bench.size == (1, 2) and occupied(sim, bench) == {(20, 20), (20, 21)}
    assert not sim.build("crate", 20, 21) and sim.build("crate", 21, 20)
    assert sim.demolish(bench.id) and not occupied(sim, bench)


def test_moving_keeps_or_changes_the_direction(sim):
    sim.build("bench", 20, 20, turns=3)
    bench = last(sim).id
    assert sim.move_building(bench, 21, 21) and sim.world.buildings[bench].turns == 3
    assert sim.move_building(bench, 21, 21, 0)               # onto its own tiles
    assert occupied(sim, sim.world.buildings[bench]) == {(21, 21), (22, 21)}


def test_turning_on_the_spot_comes_around(sim):
    sim.build("cottage", 20, 20)
    cottage = last(sim)
    seen = []
    for _ in range(4):
        assert sim.turn_building(cottage.id)
        now = sim.world.buildings[cottage.id]
        assert occupied(sim, now) == set(now.cells)
        seen.append(now.turns)
    assert seen == [1, 2, 3, 0] and now == cottage


def test_turning_without_room(sim):
    sim.build("bench", 20, 20)
    bench = last(sim).id
    sim.build("crate", 20, 21)
    assert sim.turn_building(bench)                          # shifts to a free side
    assert sim.world.buildings[bench].turns == 1
    assert (20, 21) not in occupied(sim, sim.world.buildings[bench])
    sim.move_building(bench, 20, 20, 0)
    for x, y in ((21, 21), (20, 19), (21, 19)):
        assert sim.build("crate", x, y)
    assert sim.turn_building(bench)                          # only halfway fits
    assert sim.world.buildings[bench].turns == 2


def test_spots_turn_with_the_building(sim):
    kind = sim.world.building_types["cottage"]
    spots = [Building("c", kind, 10, 10, turns).spot(0.25, 0.5) for turns in range(4)]
    assert spots == [(10.25, 10.5), (10.5, 10.25), (11.75, 10.5), (10.5, 11.75)]


def test_saved_and_old_saves_still_load(sim):
    sim.build("bench", 20, 20, turns=1)
    data = json.loads(json.dumps(dump(sim)))
    assert all(len(entry) == 4 for entry in data["world"]["buildings"])  # older versions
    again = last(restore(json.loads(json.dumps(data))))
    assert again.turns == 1 and again.cells == last(sim).cells
    del data["world"]["turned"]
    assert last(restore(data)).turns == 0


def test_the_picture_turns(sim):
    stall = StackSprite.load("bld_market_stall")
    assert stall.turned(0) is stall and stall.turned(1) is stall.turned(5)
    assert stall.turned(1).slices[0].get_size() == stall.slices[0].get_size()[::-1]
    # The same as turning the view: 90 degrees counterclockwise for three turns clockwise.
    ours, view = stall.turned(3).bake()[0], stall.bake(90)[0]
    assert pygame.image.tobytes(ours, "RGBA") == pygame.image.tobytes(view, "RGBA")


def test_tools_turn_what_is_in_hand_or_under_the_mouse(sim):
    said = []
    tools, world = WorldTools(sim, said.append), sim.world
    assert not tools.turn(None) and not tools.turn(world.get(20, 20))
    tools.pick(Tool.BUILD, "bench")
    assert tools.turn(world.get(20, 20)) and tools.use(world.get(20, 20))
    bench = last(sim)
    assert bench.turns == 1 and tools.turns == 1             # the next one faces the same way
    tools.pick(Tool.MOVE)
    tools.use(world.get(20, 21))
    assert tools.turns == 1
    tools.turn(None)
    assert tools.use(world.get(20, 20)) and world.buildings[bench.id].turns == 2
    tools.cancel()
    assert tools.turn(world.get(20, 20)) and world.buildings[bench.id].turns == 3
    tools.pick(Tool.TURN)
    assert tools.use(world.get(20, 20)) and world.buildings[bench.id].turns == 0
    assert tools.why_not(world.get(22, 22)) == "No building here"


def test_sitting_fellas_get_up():
    sim = Simulation()
    sim.economy.gold = 500
    sim.build("bench", 18, 22)
    for _ in range(14 * 20):
        sim.tick()
    bench = last(sim)
    assert any(f.seat for f in sim.fellas)
    assert sim.turn_building(bench.id)
    assert not any(f.seat for f in sim.fellas)


def test_the_key_works_in_the_game():
    app = App(hidden=True)
    app.sim.economy.gold = 500
    app.sim.fellas.clear()
    app.sim.build("bench", 20, 20)
    app.hovered = app.sim.world.get(20, 20)
    app.handle_key(pygame.K_r)
    assert last(app.sim).turns == 1
    for turns in range(4):
        app.ui.tools.pick(Tool.BUILD, "cottage")
        app.ui.tools.turns = turns
        app.draw(0)
    app.close()
