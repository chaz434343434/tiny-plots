"""Times drawing 500 stacked sprites on the full map, without a window.

Run: python tools/bench_stacks.py
"""

import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame

from game.core.world import World
from game.render.camera import ZOOMS, Camera
from game.render.renderer import Renderer
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE, present
from game.render.world_view import WorldView

SPRITES = 500
FRAMES = 300


def main() -> None:
    internal = pygame.Surface(INTERNAL_SIZE)
    window = pygame.Surface((1920, 1080))
    view = WorldView(World())
    tree = StackSprite.load("tree")
    rng = random.Random(1)
    for zoom in ZOOMS:
        # Keep every sprite inside the view so nothing is skipped.
        cx, cy = view.bounds[0] / 2, view.bounds[1] / 2
        spread_x, spread_y = 220 / zoom, 150 / zoom
        spots = [(cx + rng.uniform(-spread_x, spread_x), cy + rng.uniform(-spread_y, spread_y))
                 for _ in range(SPRITES)]
        renderer = Renderer(Camera(cx, cy, zoom))
        StackSprite.hits = StackSprite.misses = 0
        draw_ms, frame_ms = [], []
        for _ in range(FRAMES):
            start = time.perf_counter()
            internal.fill((0, 0, 0))
            view.queue(renderer)
            for x, y in spots:
                renderer.add(tree, x, y)
            renderer.flush(internal)
            drawn = time.perf_counter()
            present(internal, window, (0, 0, 0))
            draw_ms.append((drawn - start) * 1000)
            frame_ms.append((time.perf_counter() - start) * 1000)
        rate = 100 * StackSprite.hits / (StackSprite.hits + StackSprite.misses)
        print(f"zoom {zoom}: {renderer.drawn} sprites with ground, draw {statistics.median(draw_ms):.2f} ms, "
              f"with 1080p scaling {statistics.median(frame_ms):.2f} ms "
              f"(worst {max(frame_ms):.2f}, 60 FPS allows 16.67), cache hits {rate:.1f}%")


if __name__ == "__main__":
    main()
