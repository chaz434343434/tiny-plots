"""Draws the fellas: walking wobble, work bob, and a tool icon while working."""

import math

from game.core.fella import Fella, FellaState
from game.core.sim import Simulation
from game.core.tasks import FARM_TASKS
from game.render.renderer import Renderer
from game.render.stack import IconSprite, StackSprite
from game.render.world_view import TILE

LEAN = 2                   # how far the hat swings to each side, in pixels
STAND = 6                  # fellas stand toward the front edge of a tile
ICON_LIFT = 14             # just above the hat


class FellaView:
    def __init__(self, sim: Simulation):
        self.sim = sim
        self.body = StackSprite.load("fella")
        self.icons = {kind: IconSprite.load(f"icon_{kind.value}", ICON_LIFT)
                      for kind in FARM_TASKS}

    def queue(self, renderer: Renderer, alpha: float) -> None:
        for fella in self.sim.fellas:
            self._queue_one(renderer, fella, alpha)

    def _queue_one(self, renderer: Renderer, fella: Fella, alpha: float) -> None:
        # Blend the last two ticks, so 20 Hz movement looks smooth at any FPS.
        x = fella.last_x + (fella.x - fella.last_x) * alpha
        y = fella.last_y + (fella.y - fella.last_y) * alpha
        wx = (x + 0.5) * TILE + (fella.id % 3 - 1) * 3     # so shared spots do not overlap
        wy = (y + 0.5) * TILE + STAND
        lean = lift = 0
        if fella.state is FellaState.WALK:
            step = fella.walked * math.tau
            lean, lift = round(LEAN * math.sin(step)), round(abs(math.sin(step)))
        elif fella.state is FellaState.WORK:
            lift = int((self.sim.ticks + fella.id * 3) % 8 < 4)
        renderer.add(self.body, wx, wy, lean=lean, flip=fella.facing < 0, lift=lift)
        if fella.state is FellaState.WORK:
            renderer.add(self.icons[fella.task.type], wx, wy + 0.1, lift=lift)
