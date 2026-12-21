"""Every piece of the UI can be dragged to another place, which is kept in the settings.

A place is a share of the free room beside the farm (`home`), from 0 to 1 in both directions.
So a piece at the right edge stays at the right edge when the window or the menu size changes.
On the desktop the menus cover the whole screen, and a share below 0 or above 1 is a place
outside the farm's box: anywhere on the screen, and it goes along when the farm is moved.
"""

from collections.abc import Iterator

import pygame

from game.settings import Settings
from game.ui.widgets import Button, Container, Panel, Pos, Widget

DRAG_DISTANCE = 4          # menu pixels; moving less than this is a click
TITLE_BAR = 18             # the part of a menu to hold it by


def steady_size(piece: Widget) -> tuple[int, int]:
    """The size to count with. A panel that grows would wander off otherwise."""
    return getattr(piece, "steady", None) or piece.rect.size


class Loose(Container):
    """Widgets that stand anywhere. Only they count, not the space between them."""

    def contains(self, pos: Pos) -> bool:
        return any(child.rect.collidepoint(pos) for child in self.children)

    def place(self, x: int, y: int) -> None:
        for child in self.children:
            child.place(x, y)
        self.rect = self.children[0].rect.unionall([c.rect for c in self.children[1:]])

    def draw(self, surface, skin, mouse) -> None:
        for child in reversed(self.children):              # the first one gets the clicks
            child.draw(surface, skin, mouse)

    def click(self, pos) -> bool:
        return any(child.click(pos) for child in self.children)

    def tip_at(self, pos) -> str:
        return next((tip for child in self.children if (tip := child.tip_at(pos))), "")


class Held:
    """A piece under the mouse button. It only moves once the mouse went far enough."""

    def __init__(self, name: str, piece: Widget, start: Pos):
        self.name, self.piece, self.start = name, piece, start
        self.corner = piece.rect.topleft
        self.moved = False


class Mover:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.held: Held | None = None

    def arrange(self, pieces: Iterator[tuple[str, Widget, Pos]], home: pygame.Rect,
                size: tuple[int, int]) -> None:
        """Put each (name, piece, usual place in `home`) where the player wants it."""
        for name, piece, usual in pieces:
            piece.grip = True
            if self.held and self.held.moved and self.held.piece is piece:
                continue
            share = self.settings.layout.get(name)
            spot = tuple(
                max(0, min(start + (place if share is None else
                                    round(share[i] * max(0, room - steady))), whole - length))
                for i, (place, start, room, steady, length, whole) in enumerate(zip(
                    usual, home.topleft, home.size, steady_size(piece), piece.rect.size, size)))
            if piece.offset != spot or piece.rect.topleft != spot:
                piece.offset = spot
                piece.place(0, 0)

    @staticmethod
    def can_hold(piece: Widget, pos: Pos) -> bool:
        """Buttons can be held anywhere, menus by the title, where nothing else is clicked."""
        if not piece.rect.collidepoint(pos):
            return False
        if not isinstance(piece, Panel):
            return isinstance(piece, Button)
        if piece.hold >= piece.rect.height:
            return True
        return pos[1] < piece.rect.y + max(TITLE_BAR, piece.hold) and not any(
            rect.collidepoint(pos) for _, rect in piece.hit_boxes())

    def grab(self, name: str, piece: Widget, pos: Pos) -> None:
        self.held = Held(name, piece, pos)

    def drag(self, pos: Pos, size: tuple[int, int]) -> None:
        held = self.held
        if held is None:
            return
        dx, dy = pos[0] - held.start[0], pos[1] - held.start[1]
        if not held.moved and max(abs(dx), abs(dy)) < DRAG_DISTANCE:
            return
        held.moved = True
        rect = held.piece.rect.copy()
        rect.topleft = held.corner[0] + dx, held.corner[1] + dy
        rect.clamp_ip(pygame.Rect((0, 0), size))
        held.piece.offset = rect.topleft
        held.piece.place(0, 0)

    def drop(self, home: pygame.Rect) -> Pos | None:
        """Let go. Returns where to click if the piece was not dragged at all."""
        held, self.held = self.held, None
        if held is None:
            return None
        if not held.moved:
            return held.start
        share = [round((place - start) / max(1, room - length), 4) for place, start, room, length
                 in zip(held.piece.rect.topleft, home.topleft, home.size, steady_size(held.piece))]
        self.settings.layout = self.settings.layout | {held.name: share}
        return None
