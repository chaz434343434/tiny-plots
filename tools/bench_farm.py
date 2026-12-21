"""Times whole frames of a busy, decorated farm with 30 fellas, without a window.

Run: python tools/bench_farm.py
"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame

from game.core.sim import Simulation
from game.core.world import World
from game.render.camera import Camera
from game.render.daylight import NightLight, sun_shear
from game.render.fella_view import FellaView
from game.render.particles import Particles
from game.render.renderer import Renderer
from game.render.stack import ANGLE_STEPS
from game.render.viewport import INTERNAL_SIZE, present
from game.render.world_view import WorldView, load_item_sprites

FELLAS = 30


def busy_farm() -> Simulation:
    """20x20 land: 200 plots, 200 decorations, 30 fellas."""
    sim = Simulation(World(start_size=22))
    sim.economy.gold = 10**6
    crops = list(sim.world.crops)
    kinds = [k.id for k in sim.world.building_types.values() if k.decoration and k.size == (1, 1)]
    free = [t for t in sim.world.tiles if t.owned and t.occupant is None]
    for i, tile in enumerate(free):
        if tile.x % 4 == 0 or i % 2 and tile.x % 2:
            sim.world.add_building(kinds[i % len(kinds)], tile.x, tile.y)
        else:
            sim.world.set_plot(tile.x, tile.y, crops[i % len(crops)])
    paths = [t for t in sim.world.tiles if sim.world.is_walkable(t.x, t.y)]
    types = list(sim.fella_types)
    while len(sim.fellas) < FELLAS:
        n = len(sim.fellas)
        spot = paths[n * 7 % len(paths)]
        sim.add_fella(f"F{n}", (spot.x, spot.y), type_id=types[n % len(types)])
    return sim


def main() -> None:
    sim = busy_farm()
    for _ in range(20 * 90):
        sim.tick()
    items = load_item_sprites(sim.economy.items)
    view, fellas = WorldView(sim.world, items, sim.production), FellaView(sim, items)
    particles, night = Particles(sim), NightLight(INTERNAL_SIZE)
    internal, window = pygame.Surface(INTERNAL_SIZE), pygame.Surface((1920, 1080))
    stacks = len(sim.world.planted) + len(sim.world.buildings)
    print(f"{stacks} crops and buildings, {len(sim.fellas)} fellas")

    def frame(renderer: Renderer, share: float) -> float:
        start = time.perf_counter()
        sim.tick()
        view.update(1 / 60)
        particles.update(1 / 60)
        view.sun = sun_shear(share)
        view.queue(renderer)
        fellas.queue(renderer, 0.5, view.sun)
        renderer.flush(internal)
        particles.draw(internal, renderer.camera)
        night.apply(internal, share, view.lamps(renderer.camera), renderer.camera.zoom)
        present(internal, window, (0, 0, 0))
        return (time.perf_counter() - start) * 1000

    for label, zoom, share in (("day", 1, 0.3), ("day", 2, 0.3), ("night", 1, 0.85)):
        renderer = Renderer(Camera(320, 320, zoom))
        times = sorted(frame(renderer, share) for _ in range(300))
        print(f"{label}, zoom {zoom}: {renderer.drawn} sprites, frame with tick and 1080p scaling "
              f"{statistics.median(times):.2f} ms (95% under {times[284]:.2f}, "
              f"60 FPS allows 16.67)")
    renderer = Renderer(Camera(320, 320, 1))
    turns = []
    for _ in range(ANGLE_STEPS):
        renderer.camera.rotate(1)
        turns.append(frame(renderer, 0.3))
    again = [frame(renderer, 0.3) for _ in range(ANGLE_STEPS) if not renderer.camera.rotate(1)]
    print(f"first full turn: {statistics.median(turns):.0f} ms per step (worst {max(turns):.0f}), "
          f"second: {statistics.median(again):.1f} ms")


if __name__ == "__main__":
    main()
