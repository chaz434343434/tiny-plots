"""Generates placeholder sprite stacks: python tools/gen_stacks.py

A stack is a list of flat top-down slices, bottom first. Looking at the baked
stack you mostly see the rim of each slice (the object's side) and the face of
the last one (its top), so rims get darker colors than faces. "Front" is +y.
"""

import json
import random
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from game.core.buildings import load_all_building_types
from game.core.crop import load_crops
from game.core.economy import load_items
from game.render.palette import BLUE, CLAY, CREAM, GRASS, INK, LEAF, MEADOW, ORANGE, PLUM, RED, SKIN, SOIL, STRAW, WOOD

SIZE = 16


def new_slice(width: int = SIZE) -> Image.Image:
    return Image.new("RGBA", (width, SIZE))


def disc_pixels(radius: float):
    """Yield (x, y, is_rim) for a disc centered on the slice."""
    c = (SIZE - 1) / 2

    def inside(x, y):
        return (x - c) ** 2 + (y - c) ** 2 <= radius * radius

    for y in range(SIZE):
        for x in range(SIZE):
            if inside(x, y):
                rim = not all(inside(x + dx, y + dy)
                              for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                yield x, y, rim


def disc(radius: float, face, rim) -> Image.Image:
    img = new_slice()
    for x, y, is_rim in disc_pixels(radius):
        img.putpixel((x, y), rim if is_rim else face)
    return img


def box(margin: int, face, rim) -> Image.Image:
    img = new_slice()
    lo, hi = margin, SIZE - 1 - margin
    for y in range(lo, hi + 1):
        for x in range(lo, hi + 1):
            img.putpixel((x, y), rim if x in (lo, hi) or y in (lo, hi) else face)
    return img


def make_cube():
    dark, mid, light = CLAY
    return [box(2, mid, dark)] + [box(2, mid, mid) for _ in range(6)] + [box(2, light, mid)]


def make_tree():
    rng = random.Random("tree")
    slices = [disc(2.6, WOOD[1], WOOD[0])] + [disc(2.0, WOOD[2], WOOD[1]) for _ in range(3)]
    radii = (4.6, 6.2, 7.2, 7.6, 7.6, 7.2, 6.4, 5.4, 4.2, 2.6)
    for i, radius in enumerate(radii):
        height = i / (len(radii) - 1)
        img = new_slice()
        for x, y, is_rim in disc_pixels(radius):
            # Leaves get lighter with height; the jitter makes them look clumpy.
            shade = height * 3 + rng.uniform(-0.8, 0.8) + (0 if is_rim else 0.5)
            img.putpixel((x, y), LEAF[max(0, min(3, round(shade)))])
        slices.append(img)
    return slices


HATS = {"straw": (STRAW[2], STRAW[1], STRAW[0]), "leaf": (LEAF[2], LEAF[1], LEAF[0]),
        "red": (RED, CLAY[0], WOOD[0]), "blue": (BLUE[2], BLUE[1], BLUE[0]),
        "chef": (CREAM, SKIN[2], CLAY[1])}


def make_fella(hat_name: str = "straw"):
    body = [disc(2.6, WOOD[0], WOOD[0])]                       # boots
    body += [disc(3.2, BLUE[1], BLUE[0])]                      # overalls
    body += [disc(3.6, BLUE[1], BLUE[1]) for _ in range(2)]
    body += [disc(3.2, BLUE[2], BLUE[2])]                      # shirt
    head = [disc(3.6, SKIN[1], SKIN[0])]
    head += [disc(4.2, SKIN[1], SKIN[1]) for _ in range(2)]
    head += [disc(4.2, SKIN[2], SKIN[1])]
    for img in head[0:2]:                                      # eyes, two slices tall
        for x in (7, 10):                                     # looking right
            img.putpixel((x, 11), INK)
    top, side, band = HATS[hat_name]
    if hat_name == "chef":                                     # tall, no brim
        hat = [disc(4.0, band, band), disc(3.6, side, side), disc(4.6, top, side),
               disc(4.6, top, side)]
    elif hat_name == "blue":                                   # cap with a peak in front
        hat = [disc(4.4, top, band), disc(4.2, top, side), disc(3.0, top, side)]
        for x in range(8, 15):
            for y in range(9, 13):
                hat[0].putpixel((x, y), band)
    else:
        hat = [disc(5.6, top, side), disc(3.6, band, band), disc(3.2, top, side)]
    return body + head + hat


def make_plot():
    top = box(1, SOIL[1], SOIL[2])
    for y in range(3, SIZE - 2, 3):                            # furrow ridges
        for x in range(2, SIZE - 2):
            top.putpixel((x, y), SOIL[3])
            top.putpixel((x, y + 1), SOIL[2])
    return [box(0, SOIL[0], SOIL[0]), box(0, SOIL[1], SOIL[1]), top]


def make_grass(index: int):
    """Ground tile: indexes 0-1 are one checker shade, 2-3 the other; odd ones are speckled."""
    rng = random.Random(f"grass{index}")
    img = Image.new("RGBA", (SIZE, SIZE), MEADOW[index // 2])
    if index % 2:
        for _ in range(4):
            x, y = rng.randrange(1, SIZE - 2), rng.randrange(1, SIZE - 2)
            color = rng.choice((GRASS[1], GRASS[3]))
            img.putpixel((x, y), color)
            img.putpixel((x + 1, y), color)
    return [img]


def make_tuft(blades, flower=None):
    """A few grass blades: (x, y, height) each."""
    slices = [new_slice() for _ in range(max(height for _, _, height in blades))]
    for x, y, height in blades:
        for z in range(height):
            tip = z == height - 1
            slices[z].putpixel((x, y), (flower or GRASS[3]) if tip else GRASS[min(z, 1)])
    return slices


def make_cursor(color):
    """Corner brackets around a tile."""
    img = new_slice()
    last = SIZE - 1
    for i in range(5):
        for x, y in ((i, 0), (0, i)):
            for px, py in ((x, y), (last - x, y), (x, last - y), (last - x, last - y)):
                img.putpixel((px, py), color)
    return [img]


class Voxels:
    """A stack built one little block at a time; slices are added as needed."""

    def __init__(self, lift: int = 0, width: int = SIZE):
        self.lift, self.width = lift, width
        self.slices = [new_slice(width) for _ in range(lift + 1)]

    def put(self, x: int, y: int, z: int, color) -> None:
        while len(self.slices) <= z + self.lift:
            self.slices.append(new_slice(self.width))
        if 0 <= x < self.width and 0 <= y < SIZE:
            self.slices[z + self.lift].putpixel((x, y), color)

    def block(self, x0, y0, z0, width, depth, height, color) -> None:
        for z in range(z0, z0 + height):
            for y in range(y0, y0 + depth):
                for x in range(x0, x0 + width):
                    self.put(x, y, z, color)

    def blob(self, cx, cy, radius, z0, height, pick) -> None:
        """A rounded lump; pick(share of height, is_rim) chooses each color."""
        for z in range(height):
            level = z / max(1, height - 1)
            r2 = radius * radius * (1 - (level * 1.7 - 0.75) ** 2 * 0.75)

            def inside(x, y):
                return (x - cx) ** 2 + (y - cy) ** 2 <= r2

            for y in range(SIZE):
                for x in range(self.width):
                    if inside(x, y):
                        rim = not all(inside(x + a, y + b)
                                      for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                        self.put(x, y, z0 + z, pick(level, rim))


def leafy(rng):
    def pick(level, rim):
        shade = 0.4 + level * 2.4 + rng.uniform(-0.7, 0.7) + (0 if rim else 0.4)
        return LEAF[max(0, min(3, round(shade)))]
    return pick


# Crops: every function fills `v` for a growth value from 0 (seedling) to 1 (ready).

def sprout(v, x, y) -> None:
    v.put(x, y, 0, LEAF[1])
    v.put(x, y, 1, LEAF[2])
    v.put(x - 1, y, 2, LEAF[3])
    v.put(x + 1, y, 2, LEAF[3])


def grow_carrot(v, growth, rng) -> None:
    for x, y in ((4, 4), (11, 4), (4, 11), (11, 11)):
        if growth == 0:
            sprout(v, x, y)
            continue
        base = 0
        if growth == 1:                                        # orange shoulders show
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                v.put(x + dx, y + dy, 0, ORANGE)
                v.put(x + dx, y + dy, 1, ORANGE)
            base = 2
        height = 2 + round(growth * 3)
        for z in range(height):
            v.put(x, y, base + z, LEAF[1])
            reach = 1 + (z >= 2)
            if z:
                for dx, dy in ((reach, 0), (-reach, 0), (0, 1), (0, -1)):
                    v.put(x + dx, y + dy, base + z, LEAF[2 + (z >= height - 2)])


def grow_wheat(v, growth, rng) -> None:
    height = 2 + round(growth * 7)
    for y in (3, 8, 13):
        for x in (2, 5, 8, 11, 14):
            top = height + rng.randint(-1, 1) * (growth > 0)
            for z in range(top):
                head = growth > 0.5 and z >= top - 3
                if growth == 1:
                    color = STRAW[1 + (z >= top - 2)] if head else STRAW[0]
                else:
                    color = LEAF[3] if head else LEAF[1 + (z > top // 2)]
                v.put(x, y, z, color)
                if head:
                    v.put(x - 1, y, z, STRAW[1] if growth == 1 else LEAF[2])


def grow_bush(v, growth, rng, radius=5.4, height=9, fruit=None, stake=False) -> None:
    if growth == 0:
        sprout(v, 7, 8)
        return
    tall = max(3, round(height * (0.3 + 0.7 * growth)))
    wide = radius * (0.45 + 0.55 * growth)
    v.blob(7.5, 7.5, wide, 0, tall, leafy(rng))
    if stake:
        for z in range(tall + 2):
            v.put(8, 7, z, WOOD[2])
    if growth == 1 and fruit:
        color, shine = fruit
        # Fruit pokes out of the front, the sides and the top.
        for x, y, z in ((4, 12, 2), (9, 13, 3), (12, 10, 3), (6, 12, 5), (11, 11, 6),
                        (3, 8, 5), (8, 10, 8), (5, 6, 8), (11, 6, 8)):
            z = min(z, tall - 1)
            for dx in (0, 1):
                v.put(x + dx, y, z, color)
                v.put(x + dx, y, z + 1, color)
            v.put(x, y, z + 1, shine)


def grow_tomato(v, growth, rng) -> None:
    grow_bush(v, growth, rng, radius=5.0, height=10, fruit=(RED, CLAY[2]), stake=growth > 0.5)


def grow_berry(v, growth, rng) -> None:
    grow_bush(v, growth, rng, radius=6.2, height=7, fruit=PLUM)


def grow_pumpkin(v, growth, rng) -> None:
    if growth == 0:
        sprout(v, 7, 8)
        return
    leaves = ((3, 4), (12, 5), (3, 12), (12, 12), (8, 2), (7, 14))
    for x, y in leaves[:2 + round(growth * 4)]:
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            v.put(x + dx, y + dy, 1, LEAF[2 if dx or dy else 3])
        v.put(x, y, 0, LEAF[1])
    if growth < 0.5:
        return
    ripe = growth == 1
    size = 5.6 if ripe else 2 + growth * 2.6
    tall = 8 if ripe else round(size * 1.4)
    skin = (CLAY[1], ORANGE) if ripe else (LEAF[1], LEAF[2])
    v.blob(7.5, 7.5, size, 0, tall, lambda level, rim: skin[level > 0.3])
    for z in range(tall):                                      # ribs
        for x in (5, 10):
            for y in range(SIZE):
                if v.slices[z + v.lift].getpixel((x, y))[3]:
                    v.put(x, y, z, skin[0])
    for z in range(tall, tall + 2):
        v.put(7, 7, z, LEAF[0])
        v.put(8, 7, z, LEAF[0])


CROP_ART = {"carrot": grow_carrot, "wheat": grow_wheat, "tomato": grow_tomato,
            "berry": grow_berry, "pumpkin": grow_pumpkin}
SOIL_HEIGHT = 2            # crops start on top of the raised soil


def make_crop(crop_id: str, stage: int, stages: int):
    v = Voxels(lift=SOIL_HEIGHT)
    grow = CROP_ART.get(crop_id, grow_bush)                    # new crops start as a bush
    grow(v, stage / (stages - 1), random.Random(crop_id))
    return v.slices


def make_weeds():
    """Dandelions along the front and sides, with bright puffs that are hard to miss."""
    v = Voxels(lift=SOIL_HEIGHT)
    for x, y, height in ((2, 8, 4), (4, 14, 3), (8, 15, 5), (12, 14, 4), (14, 7, 5)):
        for dx in (-2, -1, 1, 2):                              # flat jagged leaves
            v.put(x + dx, y, abs(dx) - 1, LEAF[0])
        for z in range(height):
            v.put(x, y, z, LEAF[0])
        for dx, dy, dz in ((0, 0, 0), (-1, 0, 1), (0, 0, 1), (1, 0, 1), (0, 0, 2)):
            v.put(x + dx, y + dy, height + dz, CREAM)
    return v.slices


# Items: small, centered, resting on the ground.

def item_carrot(v) -> None:
    for i, half in enumerate((0, 1, 1, 2, 2)):
        v.block(4 + i, 8 - half // 2, 0, 1, 1 + half, 2 + (half > 0), ORANGE)
    for x, y, z in ((9, 8, 1), (10, 7, 2), (10, 9, 2), (11, 8, 3), (10, 8, 2), (11, 7, 2)):
        v.put(x, y, z, LEAF[2 + z % 2])


def item_wheat(v) -> None:
    for x in range(5, 11):
        for z in range(8):
            spread = 0 if 2 <= z <= 3 else 1
            if 5 + (1 - spread) <= x <= 10 - (1 - spread):
                color = WOOD[1] if z == 3 else STRAW[2 if z > 5 else (x + z) % 2]
                v.put(x, 8, z, color)
                v.put(x, 7, z, color)


def item_tomato(v) -> None:
    v.blob(7.5, 7.5, 3, 0, 5, lambda level, rim: RED)
    v.put(6, 9, 3, CLAY[2])
    for x, y in ((7, 7), (8, 7), (6, 7), (9, 7), (7, 8), (8, 6)):
        v.put(x, y, 5, LEAF[1])


def item_berry(v) -> None:
    for cx, cy, z in ((5.5, 8.5, 0), (9.5, 8.5, 0), (7.5, 7.5, 3)):
        v.blob(cx, cy, 1.8, z, 3, lambda level, rim: PLUM[0])
        v.put(int(cx), int(cy), z + 2, PLUM[1])
    v.put(7, 7, 6, LEAF[2])
    v.put(8, 7, 6, LEAF[2])


def item_pumpkin(v) -> None:
    v.blob(7.5, 7.5, 3.9, 0, 5, lambda level, rim: ORANGE)
    for z in range(5):
        for y in range(SIZE):
            for x in (6, 9):
                if v.slices[z].getpixel((x, y))[3]:
                    v.put(x, y, z, CLAY[1])
    v.block(7, 7, 5, 2, 1, 2, LEAF[0])


def item_flour(v) -> None:
    v.blob(7.5, 7.5, 3.4, 0, 6, lambda level, rim: SKIN[0] if rim else SKIN[1])
    v.block(6, 10, 2, 4, 1, 2, CREAM)                          # label
    v.block(6, 7, 6, 4, 2, 1, WOOD[1])
    v.block(5, 7, 7, 6, 2, 1, SKIN[1])


def item_jam(v) -> None:
    v.block(5, 6, 0, 6, 4, 5, PLUM[0])
    v.block(6, 9, 2, 3, 1, 2, CREAM)                           # label
    v.block(5, 6, 5, 6, 4, 2, CLAY[1])                         # lid


def jar(v, color, lid) -> None:
    v.block(5, 6, 0, 6, 4, 5, color)
    v.block(6, 9, 1, 1, 1, 3, CREAM)                           # shine
    v.block(5, 6, 5, 6, 4, 2, lid)


def item_wine(v) -> None:
    v.block(6, 6, 0, 4, 4, 5, PLUM[0])
    v.block(6, 9, 2, 4, 1, 2, CREAM)
    v.block(7, 7, 5, 2, 2, 3, PLUM[1])
    v.block(7, 7, 8, 2, 2, 1, STRAW[1])


def item_fella_part(v) -> None:
    v.block(5, 6, 0, 6, 4, 4, BLUE[1])                         # tiny overalls and a head
    v.block(6, 6, 4, 4, 4, 3, SKIN[2])
    v.block(5, 5, 7, 6, 6, 1, STRAW[1])


ITEM_ART = {"carrot": item_carrot, "wheat": item_wheat, "tomato": item_tomato,
            "berry": item_berry, "pumpkin": item_pumpkin, "flour": item_flour, "jam": item_jam,
            "pickles": lambda v: jar(v, LEAF[2], WOOD[2]), "honey": lambda v: jar(v, STRAW[1], WOOD[1]),
            "syrup": lambda v: jar(v, CLAY[0], CREAM), "wine": item_wine,
            "fella_part": item_fella_part}


def item_plain(v) -> None:
    v.block(5, 6, 0, 6, 4, 5, WOOD[2])


def make_item(item_id: str):
    v = Voxels()
    ITEM_ART.get(item_id, item_plain)(v)                       # new items start as a parcel
    return v.slices


# Buildings: a slice is as big as the footprint, 16 px per tile.

def bld_crate(v) -> None:
    v.block(1, 2, 0, 14, 12, 1, WOOD[0])
    for z in range(1, 9):
        color = WOOD[0] if z in (3, 6) else WOOD[2] if z == 8 else WOOD[1]
        for x in range(1, 15):
            v.put(x, 2, z, color)
            v.put(x, 13, z, color)
        for y in range(2, 14):
            v.put(1, y, z, color)
            v.put(14, y, z, color)
    for x in (1, 2, 13, 14):                                   # corner posts
        v.block(x, 13, 0, 1, 1, 10, WOOD[2])
        v.block(x, 2, 0, 1, 1, 10, WOOD[2])
    v.block(2, 3, 4, 12, 10, 1, WOOD[0])                       # render/crate.py puts goods on this


def bld_market_stall(v) -> None:
    v.block(2, 4, 0, 28, 9, 6, WOOD[1])                        # counter
    v.block(2, 12, 2, 28, 1, 1, WOOD[0])
    v.block(1, 3, 6, 30, 11, 1, WOOD[2])                       # table top
    rng = random.Random("stall")
    for x, color in ((4, ORANGE), (10, RED), (16, STRAW[1]), (22, PLUM[0])):
        v.block(x, 8, 7, 5, 4, 1, WOOD[0])
        for _ in range(9):
            v.put(x + rng.randint(0, 4), 8 + rng.randint(0, 3), 8, color)
        v.block(x, 11, 8, 5, 1, 1, color)
    for x in (2, 29):                                          # posts
        v.block(x, 2, 0, 1, 1, 17, WOOD[0])
        v.block(x, 13, 0, 1, 1, 14, WOOD[0])
    for y in range(1, 15):                                     # awning, sloping to the front
        for x in range(1, 31):
            color = CREAM if (x - 1) // 5 % 2 else CLAY[1]
            v.block(x, y, 17 - y // 3, 1, 1, 2, color)
    for x in range(1, 31):                                     # scalloped front edge
        if (x - 1) % 5 not in (0, 4):
            v.put(x, 14, 12, CREAM if (x - 1) // 5 % 2 else CLAY[1])


def deco_hedge(v) -> None:
    rng = random.Random("hedge")
    for z in range(9):
        inset = 1 if z in (0, 8) else 0
        for y in range(1 + inset, 15 - inset):
            for x in range(inset, 16 - inset):
                shade = (1 if y == 14 - inset else 2) + (z > 6) + rng.choice((-1, 0, 0, 0))
                v.put(x, y, z, LEAF[max(0, min(3, shade - (z < 3)))])


def deco_flowerbed(v) -> None:
    v.block(1, 2, 0, 14, 12, 2, WOOD[1])
    v.block(1, 2, 2, 14, 12, 1, WOOD[2])
    v.block(2, 3, 2, 12, 10, 1, SOIL[0])
    colors = (RED, CREAM, STRAW[2], PLUM[1], ORANGE)
    rng = random.Random("flowers")
    for y in (4, 7, 10):
        for x in (3, 6, 9, 12):
            height = rng.randint(2, 4)
            for z in range(height):
                v.put(x, y, 3 + z, LEAF[1])
            color = rng.choice(colors)
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1)):
                v.put(x + dx, y + dy, 3 + height, color)
            v.put(x, y, 4 + height, STRAW[2] if color != STRAW[2] else CREAM)


def deco_lantern(v) -> None:
    v.block(6, 6, 0, 4, 4, 2, WOOD[0])
    v.block(7, 7, 2, 2, 2, 9, WOOD[1])
    v.block(5, 5, 11, 6, 6, 1, WOOD[0])
    v.block(6, 6, 12, 4, 4, 4, STRAW[2])
    for z in range(12, 16):
        for x, y in ((5, 5), (10, 5), (5, 10), (10, 10)):
            v.put(x, y, z, WOOD[0])
    v.block(4, 4, 16, 8, 8, 1, WOOD[0])
    v.block(6, 6, 17, 4, 4, 1, WOOD[1])


def bld_sprinkler(v) -> None:
    v.block(5, 5, 0, 6, 6, 1, BLUE[0])
    v.block(7, 7, 1, 2, 2, 7, BLUE[1])
    v.block(3, 7, 8, 10, 2, 1, BLUE[1])
    v.block(7, 3, 8, 2, 10, 1, BLUE[1])
    v.block(7, 7, 9, 2, 2, 2, CREAM)
    for x, y in ((3, 7), (12, 7), (7, 3), (7, 12)):
        v.block(x, y, 9, 1, 1, 1, BLUE[2])


def house(v, wall, roof, height=9) -> None:
    """Walls with a door, windows and a roof that slopes to the front and back."""
    w = v.width
    v.block(2, 3, 0, w - 4, 11, height, wall)
    v.block(2, 13, 0, w - 4, 1, 1, WOOD[0])
    for x in (2, w - 3):
        v.block(x, 13, 0, 1, 1, height, WOOD[0])
    for z in range(6):
        for y in range(1 + z, 15 - z):
            edge = y in (1 + z, 14 - z)
            for x in range(1, w - 1):
                v.put(x, y, height + z, roof[0] if edge and x % 4 == 0 else roof[1])


def bld_workshop(v) -> None:
    house(v, WOOD[2], (BLUE[0], BLUE[1]))
    v.block(5, 13, 0, 7, 1, 8, WOOD[0])                        # wide open door
    v.block(6, 13, 1, 5, 1, 6, INK)
    v.block(17, 13, 3, 9, 1, 4, WOOD[0])                       # tool board
    v.block(19, 13, 4, 1, 1, 2, CREAM)
    v.block(22, 13, 4, 2, 1, 2, STRAW[2])


def bld_cottage(v) -> None:
    house(v, CREAM, (CLAY[0], CLAY[1]))
    v.block(13, 13, 0, 6, 1, 7, WOOD[1])
    v.put(17, 13, 3, STRAW[2])
    for x in (5, 22):
        v.block(x, 13, 3, 5, 1, 4, WOOD[0])
        v.block(x + 1, 13, 4, 3, 1, 2, BLUE[2])
    v.block(24, 5, 12, 4, 4, 6, CLAY[0])                       # chimney


def bld_mill(v) -> None:
    v.blob(7.5, 7, 6, 0, 3, lambda level, rim: SKIN[2])
    v.block(3, 3, 0, 10, 9, 13, CREAM)
    v.block(3, 11, 0, 10, 1, 1, WOOD[1])
    v.block(6, 11, 0, 4, 1, 5, WOOD[0])
    for z in range(5):
        v.block(3 + z, 3 + z // 2, 13 + z, 10 - 2 * z, 9 - z, 1, CLAY[1 - z % 2])
    for i in range(-6, 7):                                     # sails, as a cross in front
        v.put(7 + i, 13, 11 + i, WOOD[1])
        v.put(7 + i, 13, 11 - i, WOOD[1])
        if abs(i) > 2:
            v.put(8 + i, 13, 11 + i, CREAM)
            v.put(8 + i, 13, 11 - i, CREAM)
    v.block(7, 13, 11, 1, 2, 1, STRAW[2])


def bld_jam_press(v) -> None:
    v.block(2, 3, 0, 12, 10, 2, WOOD[0])
    v.block(3, 4, 2, 10, 8, 5, WOOD[2])                        # tub
    v.block(4, 5, 6, 8, 6, 1, PLUM[1])
    v.block(3, 11, 4, 10, 1, 1, WOOD[0])
    for x in (2, 13):
        v.block(x, 7, 2, 1, 2, 13, WOOD[1])
    v.block(2, 7, 14, 12, 2, 2, WOOD[1])
    v.block(7, 7, 9, 2, 2, 8, BLUE[1])                         # screw and plate
    v.block(5, 6, 8, 6, 4, 1, WOOD[1])


def bld_cellar(v) -> None:
    for z in range(8):                                         # grassy mound
        for y in range(1 + z // 2, 14):
            for x in range(1 + z, 31 - z):
                v.put(x, y, z, LEAF[1] if z < 6 else LEAF[2])
    v.block(9, 13, 0, 14, 1, 8, SKIN[1])                       # stone front
    v.block(12, 13, 0, 8, 1, 7, WOOD[0])
    v.block(13, 13, 0, 6, 1, 6, WOOD[1])
    v.block(16, 13, 0, 1, 1, 6, WOOD[0])
    for x in (4, 26):                                          # barrels
        v.blob(x, 12, 2.6, 0, 5, lambda level, rim: WOOD[2])


def bld_beehive(v) -> None:
    for x in (4, 11):
        v.block(x, 5, 0, 1, 6, 2, WOOD[0])
    for z in range(2, 11):
        inset = 0 if z < 7 else z - 6
        v.block(3 + inset, 4 + inset // 2, z, 10 - 2 * inset, 8 - inset, 1,
                STRAW[1] if z % 2 else STRAW[2])
    v.block(7, 11, 4, 2, 1, 2, INK)
    for x, y, z in ((2, 12, 9), (13, 10, 11), (10, 13, 7)):    # bees
        v.put(x, y, z, INK)
        v.put(x + 1, y, z, STRAW[2])


def bld_tree_tap(v) -> None:
    v.blob(7.5, 7, 2.6, 0, 12, lambda level, rim: WOOD[1])
    v.blob(7.5, 7, 6.8, 11, 11, leafy(random.Random("tap")))
    v.block(7, 10, 6, 2, 2, 1, BLUE[1])                        # spout and bucket
    v.block(5, 10, 0, 6, 4, 4, BLUE[1])
    v.block(6, 11, 3, 4, 2, 1, CLAY[0])


def deco_fence(v, mask: int = 10) -> None:
    """Rails toward each neighbor in the mask: 1 north, 2 east, 4 south, 8 west."""
    v.block(7, 7, 0, 2, 2, 9, WOOD[1])
    v.block(7, 7, 9, 2, 2, 1, WOOD[2])
    for z in (3, 6):
        for bit, x, y, w, d in ((1, 7, 0, 2, 7), (2, 9, 7, 7, 2), (4, 7, 9, 2, 7), (8, 0, 7, 7, 2)):
            if mask & bit:
                v.block(x, y, z, w, d, 2, WOOD[2] if z == 6 else WOOD[1])


def deco_tree(v) -> None:
    v.slices[:] = make_tree()


def deco_bench(v) -> None:
    for x in (3, 27):
        v.block(x, 4, 0, 2, 8, 3, WOOD[0])
    v.block(2, 4, 3, 28, 8, 1, WOOD[2])
    for y in (6, 9):
        v.block(2, y, 3, 28, 1, 1, WOOD[1])
    for x in (4, 26):
        v.block(x, 3, 3, 2, 1, 7, WOOD[0])
    v.block(2, 3, 6, 28, 1, 1, WOOD[1])
    v.block(2, 3, 8, 28, 1, 2, WOOD[2])


def deco_pond(v) -> None:
    def inside(x, y, grow=0.0):
        return ((x - 15.5) / (14 + grow)) ** 2 + ((y - 7.5) / (6 + grow)) ** 2 <= 1

    rng = random.Random("pond")
    for y in range(SIZE):
        for x in range(32):
            if inside(x, y):
                v.put(x, y, 0, BLUE[0] if inside(x, y, -3) else BLUE[1])
                if y % 3 == 1 and inside(x, y, -2) and (x // 4 + y) % 3 == 0:
                    v.put(x, y, 1, BLUE[2])                    # glints, the moving slice
            elif inside(x, y, 1.6):
                stone = SKIN[1] if (x // 3 + y // 2) % 2 else SKIN[2]
                v.block(x, y, 0, 1, 1, 2, stone)
    for x, y in ((8, 9), (21, 6)):                             # lily pads
        v.block(x, y, 2, 4, 2, 1, LEAF[2])
        v.put(x + 1, y + (1 if x == 8 else 0), 3, PLUM[1] if x == 8 else CREAM)
    for _ in range(5):                                         # reeds
        x = rng.randint(24, 28)
        v.block(x, 4 + rng.randint(0, 4), 2, 1, 1, rng.randint(3, 6), LEAF[1])


def deco_statue(v) -> None:
    """A stone fella with a carrot held high."""
    dark, mid, light = BLUE[1], BLUE[2], CREAM
    v.block(3, 3, 0, 10, 10, 2, WOOD[0])
    v.block(4, 4, 2, 8, 8, 4, SKIN[0])
    v.block(3, 3, 6, 10, 10, 1, SKIN[2])
    v.block(6, 11, 3, 4, 1, 2, STRAW[1])                       # plaque
    v.blob(7.5, 7.5, 3.4, 7, 6, lambda level, rim: dark if rim else mid)
    v.blob(7.5, 7.5, 3.8, 12, 5, lambda level, rim: mid if rim else light)
    v.blob(7.5, 7.5, 5.4, 16, 2, lambda level, rim: dark)
    v.blob(7.5, 7.5, 3.2, 18, 2, lambda level, rim: mid)
    v.block(12, 8, 10, 1, 1, 7, mid)
    v.block(11, 7, 17, 3, 3, 3, ORANGE)
    v.block(12, 8, 20, 1, 1, 2, LEAF[2])


BUILDING_ART = {"fence": deco_fence, "tree": deco_tree, "bench": deco_bench, "pond": deco_pond,
                "statue": deco_statue, "sprinkler": bld_sprinkler, "workshop": bld_workshop, "cottage": bld_cottage,
                "mill": bld_mill, "jam_press": bld_jam_press, "cellar": bld_cellar,
                "beehive": bld_beehive, "tree_tap": bld_tree_tap,
                "crate": bld_crate, "market_stall": bld_market_stall, "hedge": deco_hedge,
                "flowerbed": deco_flowerbed, "lantern": deco_lantern}


def bld_plain(v) -> None:
    v.block(1, 1, 0, v.width - 2, SIZE - 2, 10, WOOD[1])
    v.block(1, 1, 10, v.width - 2, SIZE - 2, 1, WOOD[2])


def make_fence(mask: int):
    v = Voxels()
    deco_fence(v, mask)
    return v.slices


def make_building(kind):
    v = Voxels(width=kind.size[0] * SIZE)
    BUILDING_ART.get(kind.id, bld_plain)(v)                    # new buildings start as a shed
    return v.slices


RIPPLES = {"deco_pond": [1]}         # slices that drift in small circles

STACKS = {
    "cube": make_cube, "tree": make_tree, "fella": make_fella,
    **{f"fella_{hat}": (lambda h=hat: make_fella(h)) for hat in HATS}, "plot": make_plot,
    **{f"grass_{i}": (lambda i=i: make_grass(i)) for i in range(4)},
    "tuft_a": lambda: make_tuft([(6, 8, 3), (8, 8, 4), (9, 9, 3)]),
    "tuft_b": lambda: make_tuft([(7, 8, 3), (9, 8, 2)]),
    "tuft_c": lambda: make_tuft([(6, 9, 3), (8, 7, 4), (10, 9, 3)], flower=CREAM),
    "tuft_d": lambda: make_tuft([(3, 7, 3), (5, 9, 4), (8, 6, 3), (10, 9, 5), (12, 7, 3)]),
    "tuft_e": lambda: make_tuft([(4, 10, 3), (6, 6, 4), (9, 8, 5), (11, 10, 3)]),
    "weeds": make_weeds,
    **{f"{crop.stack}_{i}": (lambda c=crop, i=i: make_crop(c.id, i, c.stages))
       for crop in load_crops().values() for i in range(crop.stages)},
    **{item.stack: (lambda i=item: make_item(i.id)) for item in load_items(load_crops()).values()},
    **{kind.stack: (lambda k=kind: make_building(k)) for kind in load_all_building_types().values()},
    **{f"deco_fence_{mask}": (lambda m=mask: make_fence(m)) for mask in range(16)},
    "cursor": lambda: make_cursor(CREAM),
    "cursor_locked": lambda: make_cursor(CLAY[1]),
}


# Icons: K outline, C bubble, other letters as listed.
ICON_COLORS = {"K": INK, "C": CREAM, "b": BLUE[1], "B": BLUE[2], "g": LEAF[1], "G": LEAF[2],
               "s": SOIL[1], "r": RED, "o": ORANGE, "w": WOOD[1], "y": STRAW[1], "Y": STRAW[2], "z": STRAW[0]}
ICONS = {
    "icon_plant": ("CCCCCCC", "CGGCGGC", "CCGgGCC", "CCCgCCC", "CCCgCCC", "CsssssC", "CCCCCCC"),
    "icon_water": ("CCCbCCC", "CCCbCCC", "CCbBbCC", "CbBBbbC", "CbBbbbC", "CCbbbCC", "CCCCCCC"),
    "icon_weed": ("CrCCCrC", "CCrCrCC", "CgCrCgC", "CCrgrCC", "CrCgCrC", "CCCgCCC", "CCCCCCC"),
    "icon_harvest": ("CCGCGCC", "CCCGCCC", "CooCooC", "CoooooC", "CyyyyyC", "CwywywC", "CCwwwCC"),
    "icon_carry": ("CCCCCCC", "wwwwwww", "wyyyyyw", "wwwwwww", "wyyyyyw", "wwwwwww", "CCCCCCC"),
    "icon_chat": ("CCCCCCC", "CCCCCCC", "CCCCCCC", "bCCbCCb", "CCCCCCC", "CCCCCCC", "CCCCCCC"),
    "icon_heart": ("CCCCCCC", "CrrCrrC", "rrrrrrr", "rrrrrrr", "CrrrrrC", "CCrrrCC", "CCCrCCC"),
    "icon_note": ("CCCbbbb", "CCCbCCb", "CCCbCCb", "CCCbCCb", "CbbbCbb", "CbbbCbb", "CCCCCCC"),
    "icon_wave": ("CoCoCoC", "CoCoCoC", "CoCoCoC", "oCooooo", "oooooCC", "CooooCC", "CCooCCC"),
    "icon_feed": ("CCCgCCC", "CCCgCCC", "CgggggC", "CCgggCC", "wCCgCCw", "wCCCCCw", "wwwwwww"),
    "icon_collect": ("CCCgCCC", "CCgggCC", "CgggggC", "CCCgCCC", "wCCgCCw", "wCCCCCw", "wwwwwww"),
}
COIN = ("..yyyyy..", ".yYYYYYy.", "yYYyyyYYz", "yYyYYYyYz", "yYyYYYyYz", "yYyYYYyYz", "yYYyyyYYz",
        ".yYYYYYz.", "..zzzzz..")


def make_icon(rows) -> Image.Image:
    """A speech bubble with a 7x7 picture inside and a small tail."""
    img = Image.new("RGBA", (11, 13))
    art = ["CCCCCCC", *rows, "CCCCCCC"]
    for y in range(11):
        for x in range(11):
            if (x in (0, 10)) and (y in (0, 10)):
                continue
            edge = x in (0, 10) or y in (0, 10)
            inner = 2 <= x <= 8
            letter = "K" if edge else art[y - 1][x - 2] if inner else "C"
            img.putpixel((x, y), ICON_COLORS[letter])
    for x, y, letter in ((4, 10, "K"), (5, 10, "C"), (6, 10, "K"), (5, 11, "K")):
        img.putpixel((x, y), ICON_COLORS[letter])
    return img


# Menu art. Boxes are 12x12 and get stretched with 4 px corners (9-slice).

def frame(border, fill, shine=None) -> Image.Image:
    img = Image.new("RGBA", (12, 12), fill)
    for i in range(12):
        for x, y in ((i, 0), (i, 11), (0, i), (11, i)):
            img.putpixel((x, y), border)
    if shine:
        for i in range(1, 11):
            img.putpixel((i, 1), shine)
    for x, y in ((0, 0), (11, 0), (0, 11), (11, 11)):
        img.putpixel((x, y), (0, 0, 0, 0))
    return img


def panel_image() -> Image.Image:
    img = frame(WOOD[0], CREAM)
    for i in range(1, 11):
        for x, y in ((i, 1), (i, 10), (1, i), (10, i)):
            img.putpixel((x, y), WOOD[2])
    for i in range(2, 10):
        for x, y in ((i, 2), (2, i)):
            img.putpixel((x, y), SKIN[2])
    return img


def symbol(rows, colors) -> Image.Image:
    img = Image.new("RGBA", (len(rows[0]), len(rows)))
    for y, row in enumerate(rows):
        for x, letter in enumerate(row):
            if letter != ".":
                img.putpixel((x, y), colors[letter])
    return img


def ui_images() -> dict[str, Image.Image]:
    box = ["KKKKKKKKKKK", *["KCCCCCCCCCK"] * 9, "KKKKKKKKKKK"]
    tick = [list(row) for row in box]
    for x, y in ((2, 5), (3, 6), (4, 7), (5, 6), (6, 5), (7, 4), (8, 3)):
        tick[y][x] = tick[y - 1][x] = "g"
    colors = {"K": WOOD[0], "C": CREAM, "g": LEAF[1]}
    up = ("...C...", "..CCC..", ".CCCCC.", "CCCCCCC")
    return {
        "panel": panel_image(),
        "button": frame(WOOD[0], WOOD[1], WOOD[2]),
        "button_hover": frame(WOOD[0], CLAY[0], CLAY[1]),
        "button_on": frame(LEAF[0], LEAF[1], LEAF[2]),
        "button_off": frame(WOOD[1], SOIL[1]),
        "row": frame(SKIN[2], SKIN[2]),
        "row_hover": frame(WOOD[2], STRAW[2]),
        "row_on": frame(LEAF[1], LEAF[3]),
        "check_off": symbol(box, colors),
        "check_on": symbol(["".join(row) for row in tick], colors),
        "arrow_up": symbol(up, colors),
        "arrow_down": symbol(up[::-1], colors),
        "close": symbol(("C...C", ".C.C.", "..C..", ".C.C.", "C...C"), colors),
        "coin": symbol(COIN, ICON_COLORS),
    }


def write_stack(out_dir: Path, name: str, slices) -> None:
    folder = out_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{name}_[0-9][0-9].png"):
        old.unlink()
    for i, img in enumerate(slices):
        img.save(folder / f"{name}_{i:02d}.png")
    width, height = slices[0].size
    info = {"layer_height": 1, "pivot": [width // 2, height // 2]}
    if name in RIPPLES:
        info["ripple"] = RIPPLES[name]
    (folder / f"{name}.json").write_text(json.dumps(info) + "\n")


def main(out_dir: Path = ROOT / "assets" / "stacks", ui_dir: Path | None = None) -> None:
    ui_dir = ui_dir or out_dir.parent / "ui"
    ui_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in ICONS.items():
        make_icon(rows).save(ui_dir / f"{name}.png")
    for name, img in ui_images().items():
        img.save(ui_dir / f"{name}.png")
    for name, make in STACKS.items():
        slices = make()
        write_stack(out_dir, name, slices)
        print(f"{name}: {len(slices)} slices")


if __name__ == "__main__":
    main()
