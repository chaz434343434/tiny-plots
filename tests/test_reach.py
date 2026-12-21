"""The marked tiles around a sprinkler."""

from game.core.sim import Simulation
from game.render.camera import Camera
from game.render.renderer import Renderer
from game.render.world_view import WorldView


def test_marks_what_the_sprinkler_waters():
    sim = Simulation()
    sim.economy.gold = 500
    sim.fellas.clear()
    world, view = sim.world, WorldView(sim.world)
    around = {(x, y) for x in range(19, 22) for y in range(19, 22)} - {(20, 20)}
    spot = world.get(20, 20)
    assert view.reach(spot) == [] == view.reach(spot, "crate")
    assert set(view.reach(spot, "sprinkler")) == around           # while placing it
    assert sim.build("sprinkler", 20, 20)
    assert set(view.reach(spot)) == around                        # while pointing at it
    assert view.reach(world.get(21, 20)) == []
    renderer = Renderer(Camera())
    view.queue(renderer, spot)
    assert sum(entry[4] is view.watered for entry in renderer.queue) == 8


def test_marks_stay_on_the_land_that_is_shown():
    sim = Simulation()
    view = WorldView(sim.world)
    corner = next(t for t in sim.world.tiles if t.owned)
    assert len(view.reach(corner, "sprinkler")) == 8
    view.island = True                         # on the desktop there is nothing around it
    assert len(view.reach(corner, "sprinkler")) == 3
    assert len(view.reach(sim.world.get(0, 0), "sprinkler")) == 0
