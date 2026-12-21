"""Draws the land: ground tiles, grass tufts, fog on locked tiles, hover marker."""

import math
import random

from game.core.buildings import Building
from game.core.economy import Item
from game.core.production import Production
from game.core.tile import Tile
from game.core.world import World
from game.render.camera import Camera
from game.render.palette import FOG, GHOST_BAD, GHOST_OK, WET
from game.render.renderer import GROUND, MARKS, SHADOWS, Renderer
from game.render.stack import WAVES, StackSprite
from game.render.viewport import INTERNAL_SIZE

TILE = 16                  # world units per tile
TUFT_CHANCE = 0.22
SWAY_HEIGHT = 6            # crops with more slices than this move in the wind
NOON = (0.0, -0.25)
GROUND_BLEED = 1
REVEAL_SECONDS = 0.7
REVEAL_STEPS = 6           # shades between fog and full color
REVEAL_HOP = 5             # how high new land jumps, in pixels
TUFTS = ("tuft_a", "tuft_b", "tuft_c")


# Where the items of a pile lie; more items show more of them.
PILE_SPOTS = ((0, 0, 0), (-4, 2, 0), (4, 2, 0), (-2, -4, 0), (3, -4, 0), (0, 1, 4))


def load_item_sprites(items: dict[str, Item]) -> dict[str, StackSprite]:
    return {item.id: StackSprite.load(item.stack) for item in items.values()}


class WorldView:
    def __init__(self, world: World, item_sprites: dict[str, StackSprite] | None = None,
                 production: dict[str, Production] | None = None):
        self.world = world
        self.production = {} if production is None else production    # by building id
        self.item_sprites = item_sprites or {}
        self.buildings = {kind.id: StackSprite.load(kind.stack)
                          for kind in world.building_types.values()}
        self.joined = {kind.id: [StackSprite.load(f"{kind.stack}_{i}") for i in range(16)]
                       for kind in world.building_types.values() if kind.connects}
        self._joints: dict[str, StackSprite] = {}      # building id -> its variant
        self._joints_version = -1
        self.seconds = 0.0                     # drives wind and water
        self.still = False         # reduced motion: no wind or ripples
        self.sun: tuple[float, float] | None = NOON    # shadow shear, None at night
        # Both looks of everything on the ground: [locked, owned].
        self.grass = [self._looks(f"grass_{i}", GROUND_BLEED) for i in range(4)]
        tufts = [self._looks(name) for name in TUFTS]
        self.cursors = [StackSprite.load("cursor_locked"), StackSprite.load("cursor")]

        self.ghosts = {(kind, ok): sprite.tinted(GHOST_OK if ok else GHOST_BAD)
                       for kind, sprite in self.buildings.items() for ok in (False, True)}
        plot = StackSprite.load("plot")
        plot.bleed = GROUND_BLEED
        self.soil = (plot, plot.tinted(WET))               # [dry, wet]
        self.weeds = StackSprite.load("weeds")
        self.crops = {crop.id: [StackSprite.load(f"{crop.stack}_{i}") for i in range(crop.stages)]
                      for crop in world.crops.values()}

        # Decoration comes from the world seed, so a farm always looks the same.
        rng = random.Random(world.seed)
        self.ground = []
        self.tufts = {}
        self.known_owned = [tile.owned for tile in world.tiles]
        self.reveals: dict[int, float] = {}    # tile index -> seconds since it was bought
        self.fading = {id(looks): [looks[1].tinted(self._fog_shade(i)) for i in range(REVEAL_STEPS)]
                       for looks in self.grass}
        for tile in world.tiles:
            checker = (tile.x + tile.y) % 2
            self.ground.append(self.grass[checker * 2 + (rng.random() < 0.3)])
            if rng.random() < TUFT_CHANCE:
                self.tufts[tile.x, tile.y] = (rng.choice(tufts), rng.randint(3, 13),
                                              rng.randint(4, 13))

    @staticmethod
    def _looks(name: str, bleed: int = 0) -> tuple[StackSprite, StackSprite]:
        sprite = StackSprite.load(name)
        sprite.bleed = bleed
        return sprite.tinted(FOG), sprite

    @staticmethod
    def _fog_shade(step: int) -> tuple[int, ...]:
        return tuple(c + (255 - c) * step // REVEAL_STEPS for c in FOG)

    def update(self, seconds: float) -> None:
        """Start the reveal of land that just became owned, and advance running ones."""
        self.seconds += seconds
        for index in list(self.reveals):
            self.reveals[index] += seconds
            if self.reveals[index] >= REVEAL_SECONDS:
                del self.reveals[index]
        for index, tile in enumerate(self.world.tiles):
            if tile.owned and not self.known_owned[index]:
                self.known_owned[index] = True
                self.reveals[index] = 0.0

    def _queue_goods(self, renderer: Renderer, building: Building) -> None:
        """Finished goods waiting to be collected stand in front of the building."""
        w, h = building.type.size
        goods = [item_id for item_id, n in self.production[building.id].output.items()
                 for _ in range(n)]
        for i, item_id in enumerate(goods[:3 * w]):
            renderer.add(self.item_sprites[item_id], building.x * TILE + 3 + i * 5,
                         (building.y + h) * TILE - 2, near=3)

    @property
    def bounds(self) -> tuple[int, int]:
        return self.world.width * TILE, self.world.height * TILE

    def tile_at(self, camera: Camera, screen_pos: tuple[int, int] | None) -> Tile | None:
        """The tile under a point on the internal surface."""
        if screen_pos is None:
            return None
        wx, wy = camera.screen_to_world(*screen_pos)
        return self.world.get(math.floor(wx / TILE), math.floor(wy / TILE))

    def visible_range(self, camera: Camera) -> tuple[range, range]:
        """Tile columns and rows on screen, plus a margin for tall things below."""
        width, height = INTERNAL_SIZE
        below = height + TILE * camera.zoom
        corners = [camera.screen_to_world(x, y) for x in (0, width) for y in (0, below)]
        xs, ys = [c[0] // TILE for c in corners], [c[1] // TILE for c in corners]
        return (range(max(0, int(min(xs))), min(self.world.width, int(max(xs)) + 1)),
                range(max(0, int(min(ys))), min(self.world.height, int(max(ys)) + 1)))

    def wind(self, x: float, y: float, reach: int = 1) -> int:
        """How far tops lean right now. Gusts travel across the land."""
        if self.still:
            return 0
        gust = 0.55 + 0.45 * math.sin(self.seconds * 0.4 - x * 0.006)
        return round(reach * gust * math.sin(self.seconds * 1.7 - x * 0.03 - y * 0.017))

    def _stack_of(self, building: Building) -> StackSprite:
        if not building.type.connects:
            return self.buildings[building.type.id]
        if self._joints_version != self.world.walk_version:
            self._joints.clear()
            self._joints_version = self.world.walk_version
        if building.id not in self._joints:
            around = ((0, -1), (1, 0), (0, 1), (-1, 0))
            mask = 0
            for bit, (dx, dy) in enumerate(around):
                other = self.world.building_at(building.x + dx, building.y + dy)
                mask |= (other is not None and other.type.id == building.type.id) << bit
            self._joints[building.id] = self.joined[building.type.id][mask]
        return self._joints[building.id]

    def lamps(self, camera: Camera) -> list[tuple[int, int, int]]:
        """Every lantern as (screen x, screen y, radius in unzoomed pixels)."""
        found = []
        for b in self.world.buildings.values():
            if b.type.glow:
                x, y = camera.world_to_screen((b.x + b.type.size[0] / 2) * TILE, (b.y + 0.5) * TILE)
                found.append((x, y, round(b.type.glow * TILE)))
        return found

    def queue(self, renderer: Renderer, hovered: Tile | None = None, ok: bool | None = None,
              ghost: str | None = None) -> None:
        """`ok` picks the marker color (by default: owned or not). `ghost` is a building
        type to preview at the hovered tile."""
        world, half, sun = self.world, TILE // 2, self.sun
        columns, rows = self.visible_range(renderer.camera)
        for ty in rows:
            for tx in columns:
                index = ty * world.width + tx
                tile = world.tiles[index]
                owned = tile.owned
                x, y = tx * TILE, ty * TILE
                if tile.ground_type == "soil":
                    renderer.add(self.soil[tile.wet], x + half, y + half, layer=GROUND)
                    crop = tile.crop
                    if crop:
                        sprite = self.crops[crop.type.id][crop.stage]
                        lean = self.wind(x, y) if len(sprite.slices) > SWAY_HEIGHT else 0
                        renderer.add(sprite, x + half, y + half, lean=lean)
                        if sun:
                            renderer.add(sprite.shadow(sun), x + half, y + half, layer=SHADOWS)
                        if crop.weeds:
                            # Just in front of its own crop, behind the next row.
                            renderer.add(self.weeds, x + half, y + half, near=0.1)
                    continue
                sprite, lift = self.ground[index][owned], 0
                if index in self.reveals:
                    share = self.reveals[index] / REVEAL_SECONDS
                    sprite = self.fading[id(self.ground[index])][int(share * REVEAL_STEPS)]
                    lift = round(REVEAL_HOP * 4 * share * (1 - share))
                renderer.add(sprite, x + half, y + half, layer=GROUND, lift=lift)
                tuft = self.tufts.get((tx, ty)) if tile.occupant is None else None
                if tuft:
                    looks, dx, dy = tuft
                    renderer.add(looks[owned], x + dx, y + dy, lift=lift, lean=self.wind(x, y))
        wave = 0 if self.still else int(self.seconds * 5) % WAVES
        for building in world.buildings.values():
            w, h = building.type.size
            x, y = (building.x + w / 2) * TILE, (building.y + h / 2) * TILE
            sprite, sway = self._stack_of(building), building.type.sway
            renderer.add(sprite, x, y, lean=self.wind(x, y, sway) if sway else 0, wave=wave)
            if sun:
                renderer.add(sprite.shadow(sun), x, y, layer=SHADOWS)
            if building.id in self.production:
                self._queue_goods(renderer, building)
        for (tx, ty), pile in world.piles.items():
            goods = [item_id for item_id, n in pile.items() for _ in range(n)]
            for item_id, (dx, dy, lift) in zip(goods, PILE_SPOTS):
                renderer.add(self.item_sprites[item_id], tx * TILE + half + dx,
                             ty * TILE + half + 4 + dy + lift, lift=lift, near=lift)
        if hovered is not None:
            ok = hovered.owned if ok is None else ok
            w, h = world.building_types[ghost].size if ghost else (1, 1)
            for dy in range(h):
                for dx in range(w):
                    renderer.add(self.cursors[ok], (hovered.x + dx) * TILE + half,
                                 (hovered.y + dy) * TILE + half, layer=MARKS)
            if ghost:
                renderer.add(self.ghosts[ghost, ok], (hovered.x + w / 2) * TILE,
                             (hovered.y + h / 2) * TILE, near=0.05)
