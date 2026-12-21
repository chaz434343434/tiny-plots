"""The part of the world that rarely changes, kept between frames.

- The ground with the shadows of crops and buildings is one picture, a bit larger than the
  screen. Moving the view only shifts it; a changed tile repaints only its own spot.
- Crops, tufts and buildings are a list of ready images, looked over `poll_seconds` apart.

Everything here is in "absolute" pixels: screen pixels if world point (0, 0) were at (0, 0).
"""

import math

import pygame

from game.core.tile import Tile
from game.render.camera import Camera
from game.render.cutout import Cutout
from game.render.palette import SOIL
from game.render.renderer import OBJECTS, Renderer
from game.render.stack import TILT, WAVES, StackSprite
from game.render.viewport import INTERNAL_SIZE

TILE = 16                  # world units per tile
GRASS_SWAY = 2             # pixels the tips of grass move in the wind
PUSH = 3                   # and how far they bend away from feet
SWAY_HEIGHT = 6            # crops with more slices than this move in the wind
MARGIN = 56                # the picture is this many pixels larger than the screen on each side
REACH = 40                 # unzoomed pixels that things outside may still stick into the picture
MANY = 24                  # with more changed spots than this, repaint everything
SLAB = 6                   # unzoomed pixels of earth below the edge of an island
NOWHERE = pygame.Rect(0, 0, 0, 0)


class _Plot:
    """What is remembered about one tile."""

    __slots__ = ("tile", "index", "vx", "vy", "sx", "sy", "slot", "ground", "lift", "crop",
                 "tall", "lean", "crop_entry", "weeds_entry", "tuft", "tuft_key", "tuft_entry")

    def __init__(self, tile: Tile, index: int, vx: float, vy: float, sx: int, sy: int):
        self.tile, self.index, self.vx, self.vy, self.sx, self.sy = tile, index, vx, vy, sx, sy
        self.slot = 0
        self.ground = self.crop = self.crop_entry = self.weeds_entry = None
        self.tuft = self.tuft_key = self.tuft_entry = None
        self.lift = self.lean = 0
        self.tall = False


class _Standing:
    """A building."""

    __slots__ = ("sprite", "crate", "sway", "x", "y", "vx", "vy", "sx", "sy", "key", "entry")

    def __init__(self, sprite: StackSprite, sway: int, x: float, y: float, vx, vy, sx, sy):
        self.sprite, self.sway, self.x, self.y = sprite, sway, x, y
        self.crate = None                      # the Building, if it shows the storage
        self.vx, self.vy, self.sx, self.sy = vx, vy, sx, sy
        self.key = self.entry = None


class Scene:
    def __init__(self, view):
        self.view = view                       # the WorldView
        self.key: tuple | None = None
        self.area = pygame.Rect(0, 0, 0, 0)    # what the picture covers
        self.picture: pygame.Surface | None = None
        self.polled_at = 0.0
        self.plots: list[_Plot] = []
        self.standing: list[_Standing] = []
        self.objects: list[tuple] = []
        # Ground tiles back to front, then all shadows: image and place of each.
        self.ground: list = []
        self.ground_rects: list[pygame.Rect] = []
        self.shadows: list = []
        self.shadow_rects: list[pygame.Rect] = []
        self.slabs: list = []                  # earth below the edge, when drawn as an island
        self.slab_rects: list[pygame.Rect] = []
        self._slab_images: dict[tuple, pygame.Surface] = {}
        self.cutout = Cutout()
        self.rebuilds = 0

    def show(self, renderer: Renderer) -> None:
        """Bring everything up to date and hand it to the renderer."""
        view, camera = self.view, renderer.camera
        ox, oy = camera.view_to_screen(0, 0)
        screen = pygame.Rect((-ox, -oy), INTERNAL_SIZE)
        key = (camera.turn, camera.zoom, view.world.walk_version, view.sun,
               view.island, view.offer)
        if key != self.key or not self.area.contains(screen):
            self._rebuild(camera, screen)
            self.key = key
        elif view.reveals or not 0 <= view.seconds - self.polled_at < view.poll_seconds:
            self._poll()
        renderer.backdrop = self.picture, self.area.x, self.area.y
        renderer.still = self.objects

    # Building it up

    def _rebuild(self, camera: Camera, screen: pygame.Rect) -> None:
        self.rebuilds += 1
        view, world = self.view, self.view.world
        self.to_view = camera.to_view
        self.zoom, self.degrees = zoom, degrees = camera.zoom, camera.degrees
        self.area = area = screen.inflate(2 * MARGIN, 2 * MARGIN)
        reach = area.inflate(2 * REACH * zoom, 2 * REACH * zoom)
        self.zy, half = zoom * TILT, TILE // 2

        corners = [camera.from_view(x / zoom, y / self.zy) for x in (reach.left, reach.right)
                   for y in (reach.top, reach.bottom)]
        xs, ys = [int(c[0] // TILE) for c in corners], [int(c[1] // TILE) for c in corners]
        self.plots = []
        for ty in range(max(0, min(ys)), min(world.height, max(ys) + 1)):
            for tx in range(max(0, min(xs)), min(world.width, max(xs) + 1)):
                vx, vy = camera.to_view(tx * TILE + half, ty * TILE + half)
                sx, sy = self._place(vx, vy)
                if not reach.collidepoint(sx, sy):
                    continue
                index = ty * world.width + tx
                if not view.shows(world.tiles[index]):
                    continue
                plot = _Plot(world.tiles[index], index, vx, vy, sx, sy)
                tuft = view.tufts.get((tx, ty)) if plot.tile.occupant is None else None
                if tuft:
                    looks, dx, dy = tuft
                    tvx, tvy = camera.to_view(tx * TILE + dx, ty * TILE + dy)
                    plot.tuft = looks, tvx, tvy, *self._place(tvx, tvy)
                self.plots.append(plot)
        order = sorted(self.plots, key=lambda p: (p.vy, p.vx))
        for slot, plot in enumerate(order):
            plot.slot = slot
        count = len(order)
        self.ground, self.ground_rects = [None] * count, [NOWHERE] * count
        self.shadows, self.shadow_rects = [None] * count, [NOWHERE] * count

        self.standing = []
        for building in world.buildings.values():
            w, h = building.size
            x, y = (building.x + w / 2) * TILE, (building.y + h / 2) * TILE
            vx, vy = camera.to_view(x, y)
            sx, sy = self._place(vx, vy)
            if not reach.collidepoint(sx, sy):
                continue
            sprite = view._stack_of(building)
            self.standing.append(_Standing(sprite, building.type.sway, x, y, vx, vy, sx, sy))
            if building.type.stores and view.storage is not None:
                self.standing[-1].crate = building
            if view.sun:
                image, px, py = sprite.shadow(view.sun).bake(degrees, zoom)
                self.shadows.append((image, (sx - px, sy - py)))
                self.shadow_rects.append(image.get_rect(topleft=(sx - px, sy - py)))
        if self.picture is None or self.picture.get_size() != area.size:
            self.picture = pygame.Surface(area.size)
        self._poll(paint=False)
        self._set_slabs()
        self._paint(area)

    def _set_slabs(self) -> None:
        self.slabs, self.slab_rects = [], []
        if not self.view.island:
            return
        shown = {(p.tile.x, p.tile.y) for p in self.plots}
        for p in self.plots:
            x, y = p.tile.x, p.tile.y
            if {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} <= shown:
                continue
            flat, px, py = self.view.ground[p.index][1].bake(self.degrees, self.zoom)
            key = self.degrees, self.zoom
            if key not in self._slab_images:
                self._slab_images[key] = self._slab(flat)
            place = p.sx - px, p.sy - py
            self.slabs.append((self._slab_images[key], place))
            self.slab_rects.append(self._slab_images[key].get_rect(topleft=place))

    def _slab(self, flat: pygame.Surface) -> pygame.Surface:
        """The shape of a ground tile, pulled down: light earth above dark earth."""
        shape, deep = pygame.mask.from_surface(flat), SLAB * self.zoom
        image = pygame.Surface((flat.get_width(), flat.get_height() + deep), pygame.SRCALPHA)
        for color, low, high in ((SOIL[0], deep, deep // 2), (SOIL[1], deep // 2, 0)):
            layer = shape.to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0))
            for y in range(low, high, -1):
                image.blit(layer, (0, y))
        return image

    def _place(self, vx: float, vy: float) -> tuple[int, int]:
        """The same rounding as Camera.view_to_screen."""
        return math.floor(vx * self.zoom + 0.5), math.floor(vy * self.zy + 0.5)

    def _entry(self, sprite: StackSprite, vx, vy, sx, sy, lean=0, lift=0, near=0.0, wave=0):
        image, px, py = sprite.bake(self.degrees, self.zoom, lean, False, wave)
        left, top = sx - px, sy - py - lift * self.zoom
        return (OBJECTS, vy + near, vx, image, left, top,
                left + image.get_width(), top + image.get_height())

    # Keeping it up to date

    def _poll(self, paint: bool = True) -> None:
        """Look at every tile and building in reach."""
        view = self.view
        self.polled_at = view.seconds
        dirty: list[pygame.Rect] = []
        objects: list[tuple] = []
        soil, crops, reveals, looks_at = view.soil, view.crops, view.reveals, view.ground
        still, sin, sprinkled = view.still, math.sin, view.world.sprinkled
        gust_time, sway_time = view.seconds * 0.4, view.seconds * 1.7
        feet = {} if still else {spot: self.to_view(*at)[0] for spot, at in view.feet.items()}
        for p in self.plots:
            tile = p.tile
            sprite, lift, tuft = None, 0, None
            crop = tile.crop
            if tile.ground_type == "soil":
                ground = soil[crop is not None and crop.water > 0
                              or (tile.x, tile.y) in sprinkled]
                if crop is not None:
                    sprite = crops[crop.type.id][crop.stage]
            else:
                tuft = p.tuft
                if p.index in reveals:
                    ground, lift = view.revealing(p.index)
                else:
                    ground = looks_at[p.index][tile.owned]
            if ground is not p.ground or lift != p.lift:
                p.ground, p.lift = ground, lift
                self._set_ground(p, dirty)
            if sprite is not p.crop:
                p.crop, p.crop_entry = sprite, None
                p.tall = sprite is not None and len(sprite.slices) > SWAY_HEIGHT
                self._set_shadow(p, dirty)
            if sprite is None and tuft is None:
                continue
            lean = 0
            if not still and (p.tall or tuft is not None):     # WorldView.wind, written out
                x, y = tile.x * TILE, tile.y * TILE
                lean = (0.55 + 0.45 * sin(gust_time - x * 0.006)) * sin(
                    sway_time - x * 0.03 - y * 0.017)
                if tuft is None:
                    lean = round(lean)
                elif feet and (tile.x, tile.y) in feet:
                    lean = PUSH if tuft[1] >= feet[tile.x, tile.y] else -PUSH
                else:
                    lean = round(GRASS_SWAY * lean)
            if sprite is not None:
                if p.crop_entry is None or p.lean != lean:
                    p.lean = lean
                    p.crop_entry = self._entry(sprite, p.vx, p.vy, p.sx, p.sy, lean)
                objects.append(p.crop_entry)
                if crop.weeds:
                    if p.weeds_entry is None:  # just in front of its crop, behind the next row
                        p.weeds_entry = self._entry(view.weeds, p.vx, p.vy, p.sx, p.sy, near=0.1)
                    objects.append(p.weeds_entry)
            if tuft is not None:
                key = tile.owned, lean, lift
                if key != p.tuft_key:
                    looks, vx, vy, sx, sy = tuft
                    p.tuft_key = key
                    p.tuft_entry = self._entry(looks[tile.owned], vx, vy, sx, sy, lean, lift)
                objects.append(p.tuft_entry)
        wave = 0 if still else int(view.seconds * 5) % WAVES
        for s in self.standing:
            if s.crate:
                sprite = view.crate_look(s.crate)
                if sprite is not s.sprite:
                    s.sprite, s.key = sprite, None
            key = (view.wind(s.x, s.y, s.sway) if s.sway else 0, wave if s.sprite.ripple else 0)
            if key != s.key:
                s.key = key
                s.entry = self._entry(s.sprite, s.vx, s.vy, s.sx, s.sy, key[0], wave=key[1])
            objects.append(s.entry)
        self.objects = objects
        if paint and len(dirty) > MANY:
            self._paint(self.area)
        elif paint:
            for rect in dirty:
                self._paint(rect)

    def _set_ground(self, p: _Plot, dirty: list) -> None:
        image, px, py = p.ground.bake(self.degrees, self.zoom)
        place = p.sx - px, p.sy - py - p.lift * self.zoom
        rect = image.get_rect(topleft=place)
        old = self.ground_rects[p.slot]
        dirty.append(rect.union(old) if old else rect)
        self.ground[p.slot], self.ground_rects[p.slot] = (image, place), rect

    def _set_shadow(self, p: _Plot, dirty: list) -> None:
        old, rect = self.shadow_rects[p.slot], NOWHERE
        if p.crop is not None and self.view.sun:
            image, px, py = p.crop.shadow(self.view.sun).bake(self.degrees, self.zoom)
            place = p.sx - px, p.sy - py
            rect = image.get_rect(topleft=place)
            self.shadows[p.slot] = image, place
        self.shadow_rects[p.slot] = rect
        dirty.extend(r for r in (old, rect) if r)

    def _paint(self, rect: pygame.Rect) -> None:
        """Redraw one spot of the picture from scratch."""
        rect = rect.clip(self.area)
        if not rect:
            return
        picture, left, top = self.picture, self.area.x, self.area.y
        picture.set_clip(rect.move(-left, -top))
        picture.fill(self.view.void)
        for things, rects in ((self.slabs, self.slab_rects), (self.ground, self.ground_rects),
                              (self.shadows, self.shadow_rects)):
            if things is self.shadows and self.view.island:    # no shadows in thin air
                spot = picture.subsurface(rect.move(-left, -top))
                self.cutout.take(spot)
            found = (things[i] for i in rect.collidelistall(rects))
            picture.fblits([(image, (x - left, y - top)) for image, (x, y) in found])
        picture.set_clip(None)
        if self.view.island:
            self.cutout.restore(spot)
