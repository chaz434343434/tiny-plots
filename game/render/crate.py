"""Storage crates show what is really in storage."""

import pygame

from game.render.stack import StackSprite

INSIDE = (2, 3, 12, 10)
FLOOR = 5                  # the slice on which goods lie
# Where goods lie: (right, toward the viewer, up) from the middle. More goods fill more spots.
SPOTS = ((-3, -2, 0), (3, -2, 0), (-3, 3, 0), (3, 3, 0), (0, 0, 3), (-3, -1, 4), (3, -1, 4))
FILL = (1, 2, 3, 4, 8, 15, 25)                 # this many items for each further spot


def contents(stock: list[tuple[str, int]]) -> tuple[str, ...]:
    """Which item lies on each used spot: every kind if there is room, more of what there is
    more of. Sorted by name, so the picture stays calm while numbers go up and down."""
    stock = [(item_id, n) for item_id, n in stock if n > 0]
    total = sum(n for _, n in stock)
    spots = sum(total >= n for n in FILL)
    stock = sorted(stock, key=lambda entry: (-entry[1], entry[0]))[:spots]
    shares = {item_id: 1 for item_id, _ in stock}
    for _ in range(spots - len(shares)):
        hungry = max((e for e in stock if shares[e[0]] < e[1]), key=lambda e: e[1] / shares[e[0]])
        shares[hungry[0]] += 1
    return tuple(item_id for item_id in sorted(shares) for _ in range(shares[item_id]))


def filled(crate: StackSprite, goods: list[StackSprite]) -> StackSprite:
    """The crate with these on its spots."""
    size = crate.slices[0].get_size()
    height = max([len(crate.slices)] + [FLOOR + spot[2] + len(item.slices)
                                        for spot, item in zip(SPOTS, goods)])
    slices = [pygame.Surface(size, pygame.SRCALPHA) for _ in range(height)]
    for (dx, dy, up), item in zip(SPOTS, goods):
        for i, piece in enumerate(item.slices):
            slices[FLOOR + up + i].blit(piece, (dx, dy))
    for image, wood in zip(slices, crate.slices):          # nothing pokes through the walls
        inside = pygame.Surface(size, pygame.SRCALPHA)
        inside.blit(image, INSIDE, INSIDE)
        image.fill((0, 0, 0, 0))
        image.blit(inside, (0, 0))
        image.blit(wood, (0, 0))
    return StackSprite(slices, crate.layer_height, crate.pivot)
