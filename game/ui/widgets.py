"""A small widget kit in pixel style.

Widgets have an `offset` inside their parent and an absolute `rect` on the
internal surface. A parent places its children, so moving a panel moves everything.
Clicks return True when used, and anything inside a panel counts as used.
"""

from collections.abc import Callable, Iterator

import pygame

from game.render.palette import CREAM, INK, SKIN, WOOD
from game.render.stack import ASSETS
from game.ui.font import PixelFont

Pos = tuple[int, int]
Text = str | Callable[[], str]
CORNER = 4                 # size of the fixed corners in 9-slice images
SCROLL_STEP = 12


def value_of(thing):
    """Many widget settings may be a plain value or a function that returns one."""
    return thing() if callable(thing) else thing


class Skin:
    """Shared font and 9-slice images."""

    def __init__(self):
        self.font = PixelFont()
        self.images = {name: pygame.image.load(ASSETS / "ui" / f"{name}.png")
                       for name in ("panel", "button", "button_hover", "button_on", "button_off",
                                    "row", "row_hover", "row_on", "check_on", "check_off",
                                    "arrow_up", "arrow_down", "close")}
        self._cache: dict[tuple, pygame.Surface] = {}

    def box(self, surface: pygame.Surface, name: str, rect: pygame.Rect) -> None:
        """Draw an image stretched to `rect`, keeping its corners crisp."""
        key = (name, rect.size)
        if key not in self._cache:
            if len(self._cache) > 400:
                self._cache.clear()
            self._cache[key] = nine_slice(self.images[name], rect.size)
        surface.blit(self._cache[key], rect)


def nine_slice(image: pygame.Surface, size: tuple[int, int], corner: int = CORNER) -> pygame.Surface:
    out = pygame.Surface(size, pygame.SRCALPHA)
    iw, ih = image.get_size()
    w, h = size
    c = min(corner, w // 2, h // 2)
    columns = ((0, c, 0, c), (c, iw - 2 * c, c, w - 2 * c), (iw - c, c, w - c, c))
    rows = ((0, c, 0, c), (c, ih - 2 * c, c, h - 2 * c), (ih - c, c, h - c, c))
    for sx, sw, dx, dw in columns:
        for sy, sh, dy, dh in rows:
            if dw > 0 and dh > 0:
                part = image.subsurface((sx, sy, sw, sh))
                out.blit(pygame.transform.scale(part, (dw, dh)), (dx, dy))
    return out


def draw_grip(surface: pygame.Surface, spot: pygame.Rect, mouse: Pos | None,
              color=SKIN[0]) -> None:
    """Small raised dots that say "drag me". They light up under the mouse."""
    near = mouse is not None and spot.inflate(4, 4).collidepoint(mouse)
    for x in range(spot.x, spot.right, 3):
        for y in range(spot.y, spot.bottom, 3):
            surface.fill(WOOD[0], (x, y, 2, 2))
            surface.fill(CREAM if near else color, (x, y, 1, 1))


class Widget:
    clickable = False
    grip = False               # shows dots, as the player can drag it (see movable.py)

    def __init__(self, offset: Pos, size: tuple[int, int], tip: Text = ""):
        self.offset, self.tip = offset, tip
        self.rect = pygame.Rect(offset, size)

    def place(self, x: int, y: int) -> None:
        self.rect.topleft = x + self.offset[0], y + self.offset[1]

    def draw(self, surface: pygame.Surface, skin: Skin, mouse: Pos | None) -> None:
        pass

    def click(self, pos: Pos) -> bool:
        return False

    def wheel(self, pos: Pos, steps: int) -> bool:
        return False

    def drag(self, pos: Pos) -> None:
        pass

    def release(self) -> None:
        pass

    def tip_at(self, pos: Pos) -> str:
        return value_of(self.tip) if self.rect.collidepoint(pos) else ""

    def hit_boxes(self) -> Iterator[tuple["Widget", pygame.Rect]]:
        """Every place a click does something, clipped to what is visible."""
        if self.clickable:
            yield self, self.rect.copy()


class Label(Widget):
    def __init__(self, offset: Pos, text: Text, color=INK, right: int | None = None):
        """With `right`, the text ends at that x offset instead of starting at offset[0]."""
        super().__init__(offset, (0, 8))
        self.text, self.color, self.right = text, color, right

    def draw(self, surface, skin, mouse) -> None:
        image = skin.font.render(value_of(self.text), value_of(self.color))
        x = self.rect.x
        if self.right is not None:
            x += self.right - self.offset[0] - image.get_width()
        surface.blit(image, (x, self.rect.y))


class Icon(Widget):
    def __init__(self, offset: Pos, size: tuple[int, int], image: pygame.Surface, tip: Text = ""):
        super().__init__(offset, size, tip)
        self.image = image

    def draw(self, surface, skin, mouse) -> None:
        surface.blit(self.image, self.image.get_rect(center=self.rect.center))


class Button(Widget):
    clickable = True

    def __init__(self, offset: Pos, size: tuple[int, int], text: Text, action: Callable[[], object],
                 enabled: Callable[[], bool] = lambda: True,
                 active: Callable[[], bool] = lambda: False, tip: Text = "",
                 image: str | None = None):
        super().__init__(offset, size, tip)
        self.text, self.action, self.image = text, action, image
        self.enabled, self.active = enabled, active

    def draw(self, surface, skin, mouse) -> None:
        enabled = self.enabled()
        hovered = enabled and mouse is not None and self.rect.collidepoint(mouse)
        name = ("button_off" if not enabled else "button_on" if self.active()
                else "button_hover" if hovered else "button")
        skin.box(surface, name, self.rect)
        content = (skin.images[self.image] if self.image
                   else skin.font.render(value_of(self.text), CREAM if enabled else SKIN[0]))
        middle = self.rect.centerx + (4 if self.grip else 0)
        surface.blit(content, content.get_rect(center=(middle, self.rect.centery)))
        if self.grip:
            draw_grip(surface, self.grip_spot, mouse, SKIN[2])

    @property
    def grip_spot(self) -> pygame.Rect:
        return pygame.Rect(self.rect.x + 4, self.rect.centery - 4, 5, 8)

    def click(self, pos) -> bool:
        if not self.rect.collidepoint(pos):
            return False
        if self.enabled():
            self.action()
        return True


class Checkbox(Widget):
    clickable = True

    def __init__(self, offset: Pos, text: Text, get: Callable[[], bool], toggle: Callable[[], object],
                 width: int, tip: Text = ""):
        super().__init__(offset, (width, 11), tip)
        self.text, self.get, self.toggle = text, get, toggle

    def draw(self, surface, skin, mouse) -> None:
        surface.blit(skin.images["check_on" if self.get() else "check_off"], self.rect.topleft)
        color = INK if self.get() else WOOD[1]
        surface.blit(skin.font.render(value_of(self.text), color), (self.rect.x + 14, self.rect.y + 2))

    def click(self, pos) -> bool:
        if not self.rect.collidepoint(pos):
            return False
        self.toggle()
        return True


class Slider(Widget):
    """Drag to pick a share from 0 to 1, in steps of 5%."""

    clickable = True
    KNOB = 6

    def __init__(self, offset: Pos, size: tuple[int, int], get: Callable[[], float],
                 change: Callable[[float], object], tip: Text = ""):
        super().__init__(offset, size, tip)
        self.get, self.change = get, change
        self._held = False

    def draw(self, surface, skin, mouse) -> None:
        line = pygame.Rect(self.rect.x, self.rect.centery - 2, self.rect.width, 4)
        pygame.draw.rect(surface, WOOD[2], line)
        x = self.rect.x + round(self.get() * (self.rect.width - self.KNOB))
        pygame.draw.rect(surface, WOOD[1], (line.x, line.y, x - line.x, 4))
        pygame.draw.rect(surface, WOOD[0], (x, self.rect.y, self.KNOB, self.rect.height),
                         border_radius=2)

    def click(self, pos) -> bool:
        if not self.rect.collidepoint(pos):
            return False
        self._held = True
        self.drag(pos)
        return True

    def drag(self, pos) -> None:
        if self._held:
            room = self.rect.width - self.KNOB
            share = max(0.0, min(1.0, (pos[0] - self.rect.x - self.KNOB / 2) / room))
            self.change(round(share * 20) / 20)

    def release(self) -> None:
        self._held = False


class Container(Widget):
    def __init__(self, offset: Pos, size: tuple[int, int], children: list[Widget], tip: Text = ""):
        super().__init__(offset, size, tip)
        self.children = children

    def place(self, x, y) -> None:
        super().place(x, y)
        for child in self.children:
            child.place(*self.rect.topleft)

    def draw(self, surface, skin, mouse) -> None:
        for child in self.children:
            child.draw(surface, skin, mouse)

    def click(self, pos) -> bool:
        return self.rect.collidepoint(pos) and any(c.click(pos) for c in self.children)

    def wheel(self, pos, steps) -> bool:
        return self.rect.collidepoint(pos) and any(c.wheel(pos, steps) for c in self.children)

    def drag(self, pos) -> None:
        for child in self.children:
            child.drag(pos)

    def release(self) -> None:
        for child in self.children:
            child.release()

    def tip_at(self, pos) -> str:
        if not self.rect.collidepoint(pos):
            return ""
        return next((tip for c in self.children if (tip := c.tip_at(pos))), value_of(self.tip))

    def hit_boxes(self):
        for child in self.children:
            yield from child.hit_boxes()


class Row(Container):
    """One line of a ScrollList. With an action, the row itself is a button."""

    def __init__(self, height: int, children: list[Widget],
                 action: Callable[[], object] | None = None,
                 active: Callable[[], bool] = lambda: False, tip: Text = ""):
        super().__init__((0, 0), (0, height), children, tip)
        self.action, self.active = action, active

    def draw(self, surface, skin, mouse) -> None:
        hovered = self.action and mouse is not None and self.rect.collidepoint(mouse)
        skin.box(surface, "row_on" if self.active() else "row_hover" if hovered else "row", self.rect)
        super().draw(surface, skin, mouse)

    def click(self, pos) -> bool:
        if super().click(pos):
            return True
        if self.action and self.rect.collidepoint(pos):
            self.action()
            return True
        return False

    def hit_boxes(self):
        if self.action:
            yield self, self.rect.copy()
        yield from super().hit_boxes()


class Heading(Row):
    """A plain line of text between rows."""

    def __init__(self, text: Text):
        super().__init__(13, [Label((2, 4), text, WOOD[1])])

    def draw(self, surface, skin, mouse) -> None:
        Container.draw(self, surface, skin, mouse)


class ScrollList(Widget):
    """Rows in a clipped view. The scroll bar has its own strip that rows never enter."""

    BAR = 7
    GAP = 2
    SPACING = 1

    def __init__(self, offset: Pos, size: tuple[int, int]):
        super().__init__(offset, size)
        self.rows: list[Row] = []
        self.scroll = 0
        self._grab: int | None = None          # where on the thumb it is being dragged

    @property
    def view(self) -> pygame.Rect:
        """Where rows show and can be clicked."""
        return pygame.Rect(self.rect.topleft,
                           (self.rect.width - self.BAR - self.GAP, self.rect.height))

    @property
    def track(self) -> pygame.Rect:
        return pygame.Rect(self.rect.right - self.BAR, self.rect.y, self.BAR, self.rect.height)

    @property
    def content_height(self) -> int:
        return sum(row.rect.height + self.SPACING for row in self.rows) - self.SPACING

    @property
    def max_scroll(self) -> int:
        return max(0, self.content_height - self.rect.height)

    @property
    def thumb(self) -> pygame.Rect | None:
        """The draggable part of the bar, or None when everything fits."""
        if not self.max_scroll:
            return None
        track = self.track
        height = max(10, track.height * self.rect.height // self.content_height)
        y = track.y + (track.height - height) * self.scroll // self.max_scroll
        return pygame.Rect(track.x, y, track.width, height)

    def set_rows(self, rows: list[Row]) -> None:
        self.rows = rows
        for row in rows:
            row.rect.width = self.view.width
        self.scroll_to(self.scroll)

    def scroll_to(self, scroll: int) -> None:
        self.scroll = max(0, min(self.max_scroll, scroll))
        self._layout()

    def place(self, x, y) -> None:
        super().place(x, y)
        self._layout()

    def _layout(self) -> None:
        y = self.rect.y - self.scroll
        for row in self.rows:
            row.place(self.rect.x, y)
            y += row.rect.height + self.SPACING

    def draw(self, surface, skin, mouse) -> None:
        view = self.view
        inside = mouse if mouse is not None and view.collidepoint(mouse) else None
        clip = surface.get_clip()
        surface.set_clip(view.clip(clip))
        for row in self.rows:
            if row.rect.colliderect(view):
                row.draw(surface, skin, inside)
        surface.set_clip(clip)
        thumb = self.thumb
        if thumb:
            pygame.draw.rect(surface, WOOD[2], self.track, border_radius=2)
            pygame.draw.rect(surface, WOOD[0], thumb, border_radius=2)

    def click(self, pos) -> bool:
        if self.view.collidepoint(pos):
            return any(row.click(pos) for row in self.rows)
        thumb = self.thumb
        if thumb and self.track.collidepoint(pos):
            if thumb.collidepoint(pos):
                self._grab = pos[1] - thumb.y
            else:                              # jump there and keep dragging
                self._grab = thumb.height // 2
                self.drag(pos)
            return True
        return False

    def drag(self, pos) -> None:
        thumb = self.thumb
        if self._grab is None or not thumb:
            return
        room = self.track.height - thumb.height
        self.scroll_to(round((pos[1] - self._grab - self.track.y) * self.max_scroll / room))

    def release(self) -> None:
        self._grab = None

    def wheel(self, pos, steps) -> bool:
        if not self.rect.collidepoint(pos):
            return False
        self.scroll_to(self.scroll - steps * SCROLL_STEP)
        return True

    def tip_at(self, pos) -> str:
        if not self.view.collidepoint(pos):
            return ""
        return next((tip for row in self.rows if (tip := row.tip_at(pos))), "")

    def hit_boxes(self):
        view = self.view
        for row in self.rows:
            for widget, rect in row.hit_boxes():
                if rect.colliderect(view):
                    yield widget, rect.clip(view)
        if self.thumb:
            yield self, self.track


class Panel(Container):
    """A framed window. Swallows every click inside it."""

    PAD = 7
    hold = 0                  # height of the part to drag it by, if more than the title
    pauses = False             # as a popup: the farm stands still while it is open
    is_title = False

    def __init__(self, offset: Pos, size: tuple[int, int], title: Text = "",
                 on_close: Callable[[], object] | None = None):
        super().__init__(offset, size, [])
        self.fixed: list[Widget] = [Label((self.PAD, self.PAD), title)] if title else []
        if on_close:
            self.fixed.append(Button((size[0] - 18, 5), (13, 13), "", on_close, image="close",
                                     tip="Close (Esc)"))
        self.children = self.fixed

    def set_children(self, children: list[Widget]) -> None:
        self.children = self.fixed + children
        for child in self.children:
            child.place(*self.rect.topleft)

    def draw(self, surface, skin, mouse) -> None:
        skin.box(surface, "panel", self.rect)
        super().draw(surface, skin, mouse)
        if self.grip:
            draw_grip(surface, self.grip_spot, mouse)

    @property
    def grip_spot(self) -> pygame.Rect:
        return pygame.Rect(self.rect.centerx - 9, self.rect.y + 3, 17, 5)

    def click(self, pos) -> bool:
        super().click(pos)
        return self.rect.collidepoint(pos)

    def wheel(self, pos, steps) -> bool:
        super().wheel(pos, steps)
        return self.rect.collidepoint(pos)

    def center(self, size: tuple[int, int]) -> None:
        """Move to the middle of a screen of this size."""
        self.offset = (size[0] - self.rect.width) // 2, (size[1] - self.rect.height) // 2
        self.place(0, 0)

    def refresh(self) -> None:
        """Rebuild whatever changed. Called every frame while the panel is open."""


def draw_tooltip(surface: pygame.Surface, skin: Skin, text: str, mouse: Pos) -> None:
    """A dark bubble next to the mouse that always stays on screen."""
    image = skin.font.render(text, CREAM)
    rect = image.get_rect().inflate(8, 6)
    rect.topleft = mouse[0] + 8, mouse[1] + 10
    if rect.bottom > surface.get_height() - 2:
        rect.bottom = mouse[1] - 4
    rect.clamp_ip(surface.get_rect().inflate(-4, -4))
    pygame.draw.rect(surface, INK, rect, border_radius=2)
    surface.blit(image, (rect.x + 4, rect.y + 3))
