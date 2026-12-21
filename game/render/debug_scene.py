"""Phase 2 test scene: a small forest, a few cubes, and a cube you can turn."""

import random

from game.render.renderer import GROUND, Renderer
from game.render.stack import ANGLE_STEPS, StackSprite

TILE = 16


class DebugScene:
    def __init__(self, trees: int = 200, area: tuple[int, int] = (640, 640),
                 clearing: int = 60, seed: int = 1):
        self.sprites = {n: StackSprite.load(n) for n in ("cube", "tree", "fella", "plot")}
        self.cube_step = 0
        rng = random.Random(seed)
        self.items = []    # (sprite, x, y)
        while len(self.items) < trees:
            x = rng.uniform(-area[0] / 2, area[0] / 2)
            y = rng.uniform(-area[1] / 2, area[1] / 2)
            if x * x + y * y >= clearing * clearing:
                self.items.append((self.sprites["tree"], x, y))
        for x, y in ((-40, 8), (-34, 18), (-24, 12)):
            self.items.append((self.sprites["cube"], x, y))
        for x, y in ((24, 8), (40, 24), (6, 30)):
            self.items.append((self.sprites["fella"], x, y))
        self.plots = [(24 + c * TILE, r * TILE) for c in range(2) for r in range(3)]

    def turn_cube(self, steps: int) -> None:
        self.cube_step = (self.cube_step + steps) % ANGLE_STEPS

    def queue(self, renderer: Renderer) -> None:
        for x, y in self.plots:
            renderer.add(self.sprites["plot"], x, y, layer=GROUND)
        for sprite, x, y in self.items:
            renderer.add(sprite, x, y)
        renderer.add(self.sprites["cube"], 0, 0, self.cube_step * 360 / ANGLE_STEPS)
