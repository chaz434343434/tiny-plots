"""See-through pixels for the farm on the desktop."""

import pygame

CLEAR = (12, 1, 10)        # shown as see-through; not in the palette


class Cutout:
    """Keeps see-through what was see-through, while light and shadow change every pixel."""

    def __init__(self):
        self.stencil: pygame.Surface | None = None

    def take(self, surface: pygame.Surface) -> None:
        empty = pygame.mask.from_threshold(surface, CLEAR, (1, 1, 1, 255))
        if self.stencil is None or self.stencil.get_size() != surface.get_size():
            self.stencil = pygame.Surface(surface.get_size())
            self.stencil.set_colorkey((255, 0, 255))
        empty.to_surface(self.stencil, setcolor=CLEAR, unsetcolor=(255, 0, 255))

    def restore(self, surface: pygame.Surface) -> None:
        surface.blit(self.stencil, (0, 0))
