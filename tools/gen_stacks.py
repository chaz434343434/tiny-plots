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

from game.render.palette import BLUE, CLAY, CREAM, GRASS, INK, LEAF, MEADOW, SKIN, SOIL, STRAW, WOOD

SIZE = 16


def new_slice() -> Image.Image:
    return Image.new("RGBA", (SIZE, SIZE))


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


def make_fella():
    body = [disc(2.6, WOOD[0], WOOD[0])]                       # boots
    body += [disc(3.2, BLUE[1], BLUE[0])]                      # overalls
    body += [disc(3.6, BLUE[1], BLUE[1]) for _ in range(2)]
    body += [disc(3.2, BLUE[2], BLUE[2])]                      # shirt
    head = [disc(3.6, SKIN[1], SKIN[0])]
    head += [disc(4.2, SKIN[1], SKIN[1]) for _ in range(2)]
    head += [disc(4.2, SKIN[2], SKIN[1])]
    for img in head[0:2]:                                      # eyes, two slices tall
        for x in (6, 9):
            img.putpixel((x, 11), INK)
    hat = [disc(5.6, STRAW[2], STRAW[1]),                      # brim
           disc(3.6, STRAW[0], STRAW[0]),                      # band
           disc(3.2, STRAW[2], STRAW[1])]                      # crown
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
    """A few grass blades: (x, y, height) each, up to three slices tall."""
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


STACKS = {
    "cube": make_cube, "tree": make_tree, "fella": make_fella, "plot": make_plot,
    **{f"grass_{i}": (lambda i=i: make_grass(i)) for i in range(4)},
    "tuft_a": lambda: make_tuft([(6, 8, 2), (8, 8, 3), (9, 9, 2)]),
    "tuft_b": lambda: make_tuft([(7, 8, 2), (9, 8, 1)]),
    "tuft_c": lambda: make_tuft([(6, 9, 2), (8, 7, 3), (10, 9, 2)], flower=CREAM),
    "cursor": lambda: make_cursor(CREAM),
    "cursor_locked": lambda: make_cursor(CLAY[1]),
}


def write_stack(out_dir: Path, name: str, slices) -> None:
    folder = out_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob(f"{name}_[0-9][0-9].png"):
        old.unlink()
    for i, img in enumerate(slices):
        img.save(folder / f"{name}_{i:02d}.png")
    info = {"layer_height": 1, "pivot": [SIZE // 2, SIZE // 2]}
    (folder / f"{name}.json").write_text(json.dumps(info) + "\n")


def main(out_dir: Path = ROOT / "assets" / "stacks") -> None:
    for name, make in STACKS.items():
        slices = make()
        write_stack(out_dir, name, slices)
        print(f"{name}: {len(slices)} slices")


if __name__ == "__main__":
    main()
