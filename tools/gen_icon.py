"""Makes the program icon from the game's own art: python tools/gen_icon.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame
from PIL import Image

from game.core.paths import resource_path
from game.render.palette import GRASS, INK, LEAF
from game.render.stack import StackSprite

SIZES = (16, 24, 32, 48, 64, 128, 256)


def draw() -> pygame.Surface:
    """A fella on a round patch of grass, 24x24."""
    image = pygame.Surface((24, 24), pygame.SRCALPHA)
    pygame.draw.circle(image, INK, (12, 12), 12)
    pygame.draw.circle(image, GRASS[1], (12, 12), 11)
    pygame.draw.circle(image, LEAF[2], (12, 12), 11, 1)
    body, _, _ = StackSprite.load("fella_straw").bake()
    image.blit(body, body.get_rect(center=(12, 12)))
    return image


def main() -> None:
    small = draw()
    folder = resource_path("assets", "ui")
    pygame.image.save(small, folder / "icon.png")
    art = Image.frombytes("RGBA", small.get_size(), pygame.image.tobytes(small, "RGBA"))
    # Whole-number scaling keeps pixels square; the rest is a transparent border.
    pictures = []
    for size in SIZES:
        scale = size // 24
        shown = art.resize((24 * scale,) * 2, Image.NEAREST) if scale else art.resize((size,) * 2,
                                                                                    Image.BOX)
        canvas = Image.new("RGBA", (size, size))
        canvas.paste(shown, ((size - shown.width) // 2,) * 2)
        pictures.append(canvas)
    pictures[-1].save(resource_path("tools", "icon.ico"), sizes=[(s, s) for s in SIZES],
                      append_images=pictures[:-1])


if __name__ == "__main__":
    main()
