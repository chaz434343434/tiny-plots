"""Times drawing 500 stacked sprites, without a window: python tools/bench_stacks.py"""

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame

from game.render.camera import ZOOMS, Camera
from game.render.debug_scene import DebugScene
from game.render.renderer import Renderer
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE, present

SPRITES = 500
FRAMES = 300


def main() -> None:
    internal = pygame.Surface(INTERNAL_SIZE)
    window = pygame.Surface((1920, 1080))
    for zoom in ZOOMS:
        # Keep every sprite inside the view so nothing is skipped.
        area = (440 // zoom, 300 // zoom)
        scene = DebugScene(trees=SPRITES - 13, area=area, clearing=0)
        renderer = Renderer(Camera(zoom=zoom))
        StackSprite.hits = StackSprite.misses = 0
        draw_ms, frame_ms = [], []
        for _ in range(FRAMES):
            scene.turn_cube(1)
            start = time.perf_counter()
            internal.fill((0, 0, 0))
            scene.queue(renderer)
            renderer.flush(internal)
            drawn = time.perf_counter()
            present(internal, window, (0, 0, 0))
            draw_ms.append((drawn - start) * 1000)
            frame_ms.append((time.perf_counter() - start) * 1000)
        rate = 100 * StackSprite.hits / (StackSprite.hits + StackSprite.misses)
        print(f"zoom {zoom}: {renderer.drawn} sprites, draw {statistics.median(draw_ms):.2f} ms, "
              f"with 1080p scaling {statistics.median(frame_ms):.2f} ms "
              f"(worst {max(frame_ms):.2f}, 60 FPS allows 16.67), cache hits {rate:.1f}%")


if __name__ == "__main__":
    main()
