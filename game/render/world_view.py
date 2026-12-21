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
from game.render.renderer import GROUND, MARKS, Renderer
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE

TILE = 16                  # world units per tile
TUFT_CHANCE = 0.22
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
        # Both looks of everything on the ground: [locked, owned].
        self.grass = [self._looks(f"grass_{i}") for i in range(4)]
        tufts = [self._looks(name) for name in TUFTS]
        self.cursors = [StackSprite.load("cursor_locked"), StackSprite.load("cursor")]

        self.ghosts = {(kind, ok): sprite.tinted(GHOST_OK if ok else GHOST_BAD)
                       for kind, sprite in self.buildings.items() for ok in (False, True)}
        plot = StackSprite.load("plot")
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
    def _looks(name: str) -> tuple[StackSprite, StackSprite]:
        sprite = StackSprite.load(name)
        return sprite.tinted(FOG), sprite

    @staticmethod
    def _fog_shade(step: int) -> tuple[int, ...]:
        return tuple(c + (255 - c) * step // REVEAL_STEPS for c in FOG)

    def update(self, seconds: float) -> None:
        """Start the reveal of land that just became owned, and advance running ones."""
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
                         (building.y + h) * TILE - 2)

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
        left, top = camera.screen_to_world(0, 0)
        right, bottom = camera.screen_to_world(*INTERNAL_SIZE)
        return (range(max(0, int(left // TILE)), min(self.world.width, int(right // TILE) + 1)),
                range(max(0, int(top // TILE)), min(self.world.height, int(bottom // TILE) + 2)))

    def queue(self, renderer: Renderer, hovered: Tile | None = None, ok: bool | None = None,
              ghost: str | None = None) -> None:
        """`ok` picks the marker color (by default: owned or not). `ghost` is a building
        type to preview at the hovered tile."""
        world, half = self.world, TILE // 2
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
                        renderer.add(self.crops[crop.type.id][crop.stage], x + half, y + half)
                        if crop.weeds:
                            # Just in front of its own crop, behind the next row.
                            renderer.add(self.weeds, x + half, y + half + 0.1)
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
                    renderer.add(looks[owned], x + dx, y + dy, lift=lift)
        for building in world.buildings.values():
            w, h = building.type.size
            renderer.add(self.buildings[building.type.id],
                         (building.x + w / 2) * TILE, (building.y + h / 2) * TILE)
            if building.id in self.production:
                self._queue_goods(renderer, building)
        for (tx, ty), pile in world.piles.items():
            goods = [item_id for item_id, n in pile.items() for _ in range(n)]
            for item_id, (dx, dy, lift) in zip(goods, PILE_SPOTS):
                renderer.add(self.item_sprites[item_id], tx * TILE + half + dx,
                             ty * TILE + half + 4 + dy + lift, lift=lift)
        if hovered is not None:
            ok = hovered.owned if ok is None else ok
            w, h = world.building_types[ghost].size if ghost else (1, 1)
            for dy in range(h):
                for dx in range(w):
                    renderer.add(self.cursors[ok], (hovered.x + dx) * TILE + half,
                                 (hovered.y + dy) * TILE + half, layer=MARKS)
            if ghost:
                renderer.add(self.ghosts[ghost, ok], (hovered.x + w / 2) * TILE,
                             (hovered.y + h / 2) * TILE + 0.05)
