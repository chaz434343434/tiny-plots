"""Draws the fellas: walking wobble, work bob, and a tool icon while working."""

import math

from game.core.fella import Fella, FellaState
from game.core.sim import Simulation
from game.core.tasks import JOBS
from game.render.camera import Camera
from game.render.renderer import SHADOWS, Renderer
from game.render.stack import IconSprite, StackSprite
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import TILE

LEAN = 2                   # how far the hat swings to each side, in pixels
SEAT_HEIGHT = 4            # of a bench
STAND = 6                  # fellas stand toward the front edge of a tile
HAT_TOP = 12               # where carried items sit
ICON_LIFT = 14             # just above the hat
OUTSIDE = 60               # farther off the screen than this, nothing of them shows
ITEM_STEP = 4              # height of each carried item


class FellaView:
    def __init__(self, sim: Simulation, item_sprites: dict[str, StackSprite]):
        self.sim = sim
        self.item_sprites = item_sprites
        self.bodies = {kind.hat: StackSprite.load(f"fella_{kind.hat}")
                       for kind in sim.fella_types.values()}
        self.icons = {kind: IconSprite.load(f"icon_{kind.value}", ICON_LIFT)
                      for kind in JOBS}
        self.moods = {name: IconSprite.load(f"icon_{name}", ICON_LIFT)
                      for name in ("chat", "heart", "note", "wave")}
        self.flipped: dict[int, bool] = {}     # fella id -> faces left on the screen

    def _spot(self, camera: Camera, fella: Fella, x: float, y: float) -> tuple[float, float, int]:
        """Where the feet go: world x and y, and how high. The sideways shift keeps
        fellas on the same tile apart."""
        if fella.leisure == "sit" and fella.state is FellaState.RELAX:
            bench, number, _ = fella.seat
            bench = self.sim.world.buildings.get(bench)
            if bench:
                x, y = bench.spot(number + 0.5, 9 / TILE)
                return x * TILE, y * TILE, SEAT_HEIGHT
        dx, dy = camera.from_view((fella.id % 3 - 1) * 3, STAND)
        return (x + 0.5) * TILE + dx, (y + 0.5) * TILE + dy, 0

    def fella_at(self, camera: Camera, pos: tuple[int, int]) -> Fella | None:
        """The front-most fella drawn at this point of the internal surface."""
        found, nearest, z = None, 0, camera.zoom
        for fella in self.sim.fellas:
            wx, wy, high = self._spot(camera, fella, fella.x, fella.y)
            sx, sy = camera.world_to_screen(wx, wy)
            if (abs(pos[0] - sx) <= 6 * z and -17 * z <= pos[1] - sy + high * z <= 3 * z
                    and (found is None or sy >= nearest)):
                found, nearest = fella, sy
        return found

    def queue(self, renderer: Renderer, alpha: float,
              sun: tuple[float, float] | None = None) -> None:
        for fella in self.sim.fellas:
            self._queue_one(renderer, fella, alpha, sun)

    def _queue_one(self, renderer: Renderer, fella: Fella, alpha: float, sun) -> None:
        # Blend the last two ticks, so 20 Hz movement looks smooth at any FPS.
        camera = renderer.camera
        x = fella.last_x + (fella.x - fella.last_x) * alpha
        y = fella.last_y + (fella.y - fella.last_y) * alpha
        wx, wy, lift = self._spot(camera, fella, x, y)
        sx, sy = camera.world_to_screen(wx, wy)
        room = OUTSIDE * camera.zoom
        if not (-room < sx < INTERNAL_SIZE[0] + room and -room < sy < INTERNAL_SIZE[1] + room):
            return
        sideways = camera.to_view(fella.x - fella.last_x, fella.y - fella.last_y)[0]
        if abs(sideways) > 0.01:
            self.flipped[fella.id] = sideways < 0
        lean, ticks = 0, self.sim.ticks
        if fella.state in (FellaState.WALK, FellaState.STROLL):
            step = fella.walked * math.tau
            lean, lift = round(LEAN * math.sin(step)), round(abs(math.sin(step)))
        elif fella.state is FellaState.WORK:
            lift = int((ticks + fella.id * 3) % 8 < 4)
        elif fella.state is FellaState.RELAX and fella.leisure == "wave":
            lean = 1 if ticks % 10 < 5 else -1
        body, upright = self.bodies[fella.type.hat], -camera.degrees
        near = 4 if lift == SEAT_HEIGHT else 0
        renderer.add(body, wx, wy, angle=upright, lean=lean,
                     flip=self.flipped.get(fella.id, False), lift=lift, near=near)
        if sun:
            renderer.add(body.shadow(sun), wx, wy, layer=SHADOWS)
        carried = [item_id for item_id, n in fella.carrying.items() for _ in range(n)]
        dx, dy = camera.from_view(lean, 0)
        for i, item_id in enumerate(carried):
            renderer.add(self.item_sprites[item_id], wx + dx, wy + dy, angle=upright,
                         lift=lift + HAT_TOP + i * ITEM_STEP, near=0.01 * (i + 1))
        icon = self._icon(fella)
        if icon:
            above = len(carried) * ITEM_STEP + 3 if carried else 0
            renderer.add(icon, wx, wy, lift=lift + above, near=near + 0.1)

    def _icon(self, fella: Fella) -> IconSprite | None:
        """The bubble over the head, if any."""
        if fella.state is FellaState.WORK:
            return self.icons[fella.task.type]
        if fella.state is not FellaState.RELAX:
            return None
        beat = self.sim.ticks // 30 + fella.id         # neighbors take turns
        if fella.leisure == "wave":
            return self.moods["wave"]
        if fella.leisure == "chat" and beat % 2:
            return self.moods[("chat", "heart", "chat", "note")[beat // 2 % 4]]
        if fella.leisure == "sit" and beat % 9 == 0:
            return self.moods["note" if beat % 2 else "heart"]
        return None
