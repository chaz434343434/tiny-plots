"""Draws the land: ground tiles, grass tufts, fog on locked tiles, hover marker."""

import math
import random

import pygame

from game.core.buildings import Building
from game.core.economy import Inventory, Item
from game.core.production import Production
from game.core.tile import Tile
from game.core.world import World
from game.render.camera import Camera
from game.render.crate import contents, filled
from game.render.palette import BLUE, FOG, GHOST_BAD, GHOST_OK, VOID, WET
from game.render.renderer import MARKS, Renderer
from game.render.scene import TILE, Scene
from game.render.stack import StackSprite

TUFT_CHANCE = 0.22
NOON = (0.0, -0.25)
GROUND_BLEED = 1
REVEAL_SECONDS = 0.7
REVEAL_STEPS = 6           # shades between fog and full color
REVEAL_HOP = 5             # how high new land jumps, in pixels
TUFTS = ("tuft_a", "tuft_b", "tuft_c")
CLUMPS = ("tuft_d", "tuft_e")                  # wider, on many of the other tiles
CLUMP_CHANCE = 0.4


# Where the items of a pile lie; more items show more of them.
PILE_SPOTS = ((0, 0, 0), (-4, 2, 0), (4, 2, 0), (-2, -4, 0), (3, -4, 0), (0, 1, 4))


def load_item_sprites(items: dict[str, Item]) -> dict[str, StackSprite]:
    return {item.id: StackSprite.load(item.stack) for item in items.values()}


class WorldView:
    def __init__(self, world: World, item_sprites: dict[str, StackSprite] | None = None,
                 production: dict[str, Production] | None = None,
                 storage: Inventory | None = None):
        self.world = world
        self.storage = storage                 # shown in the crates
        self._crates: dict[tuple, StackSprite] = {}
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
        clumps = [self._looks(name) for name in CLUMPS]
        self.flowers = [tufts[2]]              # looks with a blossom, for butterflies
        self.feet: dict[tuple[int, int], tuple[float, float]] = {}     # tile -> who walks there
        wet = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        wet.fill((*BLUE[2], 255), (1, 1, TILE - 2, TILE - 2))
        wet.fill((*BLUE[2], 160), (2, 2, TILE - 4, TILE - 4))
        self.watered = StackSprite([wet])      # marks what a sprinkler reaches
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
        self._owned_version = -1
        self._lamps: list[tuple[float, float, int]] = []
        self._lamps_version = -1
        self.poll_seconds = 0.0    # how old the look of crops may get; 0 is always fresh
        self.island = False        # draw only the player's land, on `void`
        self.offer = False         # as an island, also draw the land that can be bought
        self.void = VOID
        self.scene = Scene(self)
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
        more = random.Random(f"clumps {world.seed}")
        for tile in world.tiles:
            spot = more.random() < CLUMP_CHANCE, more.choice(clumps), more.randint(6, 10)
            if spot[0] and (tile.x, tile.y) not in self.tufts:
                self.tufts[tile.x, tile.y] = spot[1], spot[2], more.randint(7, 11)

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
        if self._owned_version == self.world.walk_version:
            return
        self._owned_version = self.world.walk_version
        for index, tile in enumerate(self.world.tiles):
            if tile.owned and not self.known_owned[index]:
                self.known_owned[index] = True
                self.reveals[index] = 0.0

    def revealing(self, index: int) -> tuple[StackSprite, int]:
        """Look and height of a tile that was just bought."""
        share = self.reveals[index] / REVEAL_SECONDS
        return (self.fading[id(self.ground[index])][int(share * REVEAL_STEPS)],
                round(REVEAL_HOP * 4 * share * (1 - share)))

    def _queue_goods(self, renderer: Renderer, building: Building) -> None:
        """Finished goods stand in front of the building, also those it keeps."""
        w, h = building.size
        production = self.production[building.id]
        goods = [item_id for stock in (production.output, production.stored)
                 for item_id, n in stock.items() for _ in range(n)]
        for i, item_id in enumerate(goods[:3 * w]):
            renderer.add(self.item_sprites[item_id], building.x * TILE + 3 + i * 5,
                         (building.y + h) * TILE - 2, near=3)

    @property
    def bounds(self) -> tuple[int, int]:
        return self.world.width * TILE, self.world.height * TILE

    def shows(self, tile: Tile) -> bool:
        return (not self.island or tile.owned
                or (self.offer and self.world.touches_owned(tile.x, tile.y)))

    def shown_land(self) -> pygame.Rect:
        """What is shown, in world units."""
        shown = [t for t in self.world.tiles if self.shows(t)]
        left, top = min(t.x for t in shown), min(t.y for t in shown)
        return pygame.Rect(left * TILE, top * TILE, (max(t.x for t in shown) - left + 1) * TILE,
                           (max(t.y for t in shown) - top + 1) * TILE)

    def tile_at(self, camera: Camera, screen_pos: tuple[int, int] | None) -> Tile | None:
        """The tile under a point on the internal surface."""
        if screen_pos is None:
            return None
        wx, wy = camera.screen_to_world(*screen_pos)
        tile = self.world.get(math.floor(wx / TILE), math.floor(wy / TILE))
        return tile if tile and self.shows(tile) else None

    def wind(self, x: float, y: float, reach: int = 1) -> int:
        """How far tops lean right now. Gusts travel across the land."""
        if self.still:
            return 0
        gust = 0.55 + 0.45 * math.sin(self.seconds * 0.4 - x * 0.006)
        return round(reach * gust * math.sin(self.seconds * 1.7 - x * 0.03 - y * 0.017))

    def crate_look(self, building: Building) -> StackSprite:
        """The crate with what is in storage right now."""
        empty, turns = self.buildings[building.type.id], building.turns
        goods = contents(self.storage.items()) if self.storage else ()
        if not goods:
            return empty.turned(turns)
        key = building.type.id, goods
        if key not in self._crates:
            if len(self._crates) > 100:
                self._crates.clear()
            self._crates[key] = filled(empty, [self.item_sprites[i] for i in goods])
        return self._crates[key].turned(turns)

    def _stack_of(self, building: Building) -> StackSprite:
        if not building.type.connects:
            return self.buildings[building.type.id].turned(building.turns)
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
            if not mask:                       # alone, so the player says where it points
                self._joints[building.id] = self._joints[building.id].turned(building.turns)
        return self._joints[building.id]

    def lamps(self, camera: Camera) -> list[tuple[int, int, int]]:
        """Every lantern as (screen x, screen y, radius in unzoomed pixels)."""
        if self._lamps_version != self.world.walk_version:
            self._lamps_version = self.world.walk_version
            self._lamps = [((b.x + b.size[0] / 2) * TILE, (b.y + b.size[1] / 2) * TILE,
                            round(b.type.glow * TILE))
                           for b in self.world.buildings.values() if b.type.glow]
        return [(*camera.world_to_screen(x, y), radius) for x, y, radius in self._lamps]

    def reach(self, tile: Tile, ghost: str | None = None, turns: int = 0) -> list[tuple[int, int]]:
        """The tiles to mark: what a sprinkler waters, if one is on this tile or about to be."""
        world = self.world
        building = (Building("", world.building_types[ghost], tile.x, tile.y, turns) if ghost
                    else world.building_at(tile.x, tile.y))
        if building is None or not building.type.aura:
            return []
        return [cell for cell in building.around(building.type.aura["radius"])
                if cell not in building.cells and (t := world.get(*cell)) and self.shows(t)]

    def queue(self, renderer: Renderer, hovered: Tile | None = None, ok: bool | None = None,
              ghost: str | None = None, turns: int = 0) -> None:
        """`ok` picks the marker color (by default: owned or not). `ghost` is a building
        type to preview at the hovered tile, after `turns` quarter turns."""
        world, half = self.world, TILE // 2
        self.scene.show(renderer)
        for building_id in self.production:
            building = world.buildings.get(building_id)
            if building:
                self._queue_goods(renderer, building)
        for (tx, ty), pile in world.piles.items():
            goods = [item_id for item_id, n in pile.items() for _ in range(n)]
            for item_id, (dx, dy, lift) in zip(goods, PILE_SPOTS):
                renderer.add(self.item_sprites[item_id], tx * TILE + half + dx,
                             ty * TILE + half + 4 + dy + lift, lift=lift, near=lift)
        if hovered is not None:
            ok = hovered.owned if ok is None else ok
            for x, y in self.reach(hovered, ghost, turns):
                renderer.add(self.watered, x * TILE + half, y * TILE + half, layer=MARKS)
            w, h = world.building_types[ghost].turned_size(turns) if ghost else (1, 1)
            for dy in range(h):
                for dx in range(w):
                    renderer.add(self.cursors[ok], (hovered.x + dx) * TILE + half,
                                 (hovered.y + dy) * TILE + half, layer=MARKS)
            if ghost:
                renderer.add(self.ghosts[ghost, ok].turned(turns), (hovered.x + w / 2) * TILE,
                             (hovered.y + h / 2) * TILE, near=0.05)
