"""Always-visible info: gold, stored items, sell buttons and short messages."""

from collections.abc import Callable

import pygame

from game.core.sim import Simulation
from game.render.palette import CREAM, INK, STRAW, WOOD
from game.render.viewport import INTERNAL_SIZE
from game.ui.art import UiArt
from game.ui.movable import Loose
from game.ui.widgets import Button, Icon, Label, Panel, Widget

MARGIN = 4
ROW = 14
WIDTH = 84
TOAST_SECONDS = 1.8
GOAL_SECONDS = 5.0


class StockRow(Widget):
    """One kind of stored item. A click decides whether it may be sold."""

    def __init__(self, offset, item, economy, image: pygame.Surface, toggle: Callable):
        super().__init__(offset, (WIDTH - 12, ROW), self._about)
        self.clickable = item.price > 0        # parts are never sold anyway
        self.item, self.economy, self.image, self.toggle = item, economy, image, toggle

    def _about(self) -> str:
        if not self.clickable:
            return f"{self.item.name}: makes new fellas\nNew ones stay in the workshop"
        if self.economy.is_kept(self.item.id):
            return f"{self.item.name}: not for sale\nClick to sell it again"
        held = min(self.economy.reserved[self.item.id], self.economy.storage[self.item.id])
        kept = f"\n{held} kept for your buildings" if held else ""
        return f"{self.item.name}: sells for {self.item.price} gold{kept}\nClick to keep all"

    def draw(self, surface, skin, mouse) -> None:
        x, y = self.rect.topleft
        surface.blit(self.image, self.image.get_rect(center=(x + 6, y + ROW // 2)))
        count = skin.font.render(f"{self.economy.storage[self.item.id]}", INK)
        surface.blit(count, (self.rect.right - 2 - count.get_width(), y + 3))
        if self.economy.is_kept(self.item.id):             # a small padlock
            surface.fill(WOOD[0], (x + 18, y + 2, 5, 4))
            surface.fill(CREAM, (x + 19, y + 3, 3, 3))
            surface.fill(WOOD[0], (x + 17, y + 5, 7, 6))
            surface.fill(STRAW[2], (x + 18, y + 6, 5, 4))

    def click(self, pos) -> bool:
        if not self.clickable or not self.rect.collidepoint(pos):
            return False
        self.toggle()
        return True


class Hud(Loose):
    def __init__(self, sim: Simulation, art: UiArt,
                 sound: Callable[[str], object] = lambda name: None):
        super().__init__((0, 0), INTERNAL_SIZE, [])
        self.size = INTERNAL_SIZE
        self.floor = INTERNAL_SIZE[1]          # bottom of the whole screen of menus
        self.sim, self.art, self.sound = sim, art, sound
        economy = sim.economy
        self.seen_earned = economy.earned
        self.seen_goals = len(sim.progress.done)
        self.toasts: list[list] = []           # [text, seconds left]
        self.sell_button = Button((0, 0), (WIDTH, 15), "Sell all", self._sell_all,
                                  lambda: sim.can_sell and bool(economy.for_sale()),
                                  tip=self._sell_tip)
        self.auto_button = Button((0, 0), (WIDTH, 15),
                                  lambda: f"Auto-sell {'on' if economy.auto_sell else 'off'}",
                                  self._toggle_auto, active=lambda: economy.auto_sell,
                                  tip="Market stalls sell a few\nitems every few seconds")
        self.resize(INTERNAL_SIZE)

    def resize(self, size: tuple[int, int]) -> None:
        self.size = size
        left, bottom = size[0] - MARGIN - WIDTH, size[1] - MARGIN
        # Where things are until the player drags them somewhere else.
        self.usual = {"gold": (left, MARGIN), "sell": (left, bottom - 32),
                      "auto": (left, bottom - 15)}
        self.sell_button.offset, self.auto_button.offset = self.usual["sell"], self.usual["auto"]
        self._shown = None
        self.refresh()

    def catch_up(self) -> None:
        """Do not announce what happened until now."""
        self.seen_earned = self.sim.economy.earned
        self.seen_goals = len(self.sim.progress.done)

    def _sell_all(self) -> None:
        self.sim.sell_all()
        self.sim.progress.add("sell_buttons")

    def _sell_tip(self) -> str:
        economy, held = self.sim.economy, []
        for item_id, n in economy.storage.items():
            n = min(n, economy.reserved[item_id])
            if n and economy.items[item_id].price and not economy.is_kept(item_id):
                held.append(f"{n} {economy.items[item_id].name}")
        if not held:
            return "Sell everything in storage,\nbut not what you keep"
        return "Sell everything but what\nbuildings need next:\n" + ", ".join(held)

    def _toggle_kept(self, item) -> None:
        self.sim.economy.toggle_kept(item.id)
        kept = self.sim.economy.is_kept(item.id)
        self.say(f"{item.name}: {'not for sale' if kept else 'for sale'}")

    def _toggle_auto(self) -> None:
        self.sim.progress.add("sell_buttons")
        self.sim.economy.auto_sell = not self.sim.economy.auto_sell

    def refresh(self) -> None:
        """Rebuild the stock list when the kinds of stored items change."""
        economy = self.sim.economy
        kinds = [item_id for item_id, _ in economy.storage.items()]
        if kinds == self._shown:
            return
        self._shown = kinds
        self.panel = Panel(self.usual["gold"],
                           (WIDTH, 8 + ROW * (1 + len(kinds))))
        rows = [Icon((6, 4), (WIDTH - 12, ROW), self._left(self.art.coin),
                     tip=lambda: f"Gold\nCozy bonus: +{self.sim.coziness}% on prices"),
                Label((0, 7), lambda: f"{economy.gold}", WOOD[0], right=WIDTH - 8)]
        for i, item_id in enumerate(kinds, start=1):
            item = economy.items[item_id]
            rows.append(StockRow((6, 4 + i * ROW), item, economy, self.art.items[item_id],
                                 lambda chosen=item: self._toggle_kept(chosen)))
        self.panel.set_children(rows)
        self.panel.hold = self.panel.rect.height
        self.panel.steady = WIDTH, 8 + ROW     # its top stays when there is more in stock
        self.children = [self.panel, self.sell_button, self.auto_button]
        self.place(0, 0)

    @staticmethod
    def _left(image: pygame.Surface) -> pygame.Surface:
        """Pad an icon to the full row, so its tooltip covers the whole row."""
        row = pygame.Surface((WIDTH - 12, max(ROW, image.get_height())), pygame.SRCALPHA)
        row.blit(image, image.get_rect(center=(6, row.get_height() // 2)))
        return row

    def pieces(self):
        for name, piece in (("gold", self.panel), ("sell", self.sell_button),
                            ("auto", self.auto_button)):
            yield name, piece, self.usual[name]

    def say(self, text: str, seconds: float = TOAST_SECONDS) -> None:
        self.toasts = [t for t in self.toasts if t[0] != text][-3:] + [[text, seconds]]

    def update(self, seconds: float) -> None:
        for toast in self.toasts:
            toast[1] -= seconds
        self.toasts = [toast for toast in self.toasts if toast[1] > 0]
        gained = self.sim.economy.earned - self.seen_earned
        if gained > 0:
            self.seen_earned = self.sim.economy.earned
            self.say(f"+{gained} gold")
            self.sound("coin")
        for goal_id in self.sim.progress.done[self.seen_goals:]:
            goal = self.sim.progress.achievements[goal_id]
            self.say(f"Goal reached: {goal.name}", GOAL_SECONDS)
            self.sound("goal")
        self.seen_goals = len(self.sim.progress.done)
        self.refresh()

    def draw(self, surface, skin, mouse) -> None:
        super().draw(surface, skin, mouse)
        panel, step = self.panel.rect, 14
        y = panel.bottom + 3
        if y + 4 * step > self.floor:                    # no room below: stack them upward
            y, step = panel.top - 15, -14
        for text, left in reversed(self.toasts):
            image = skin.font.render(text, STRAW[2] if text.startswith("+") else CREAM)
            box = pygame.Surface((image.get_width() + 6, 12))
            box.fill(INK)
            box.blit(image, (3, 2))
            box.set_alpha(min(255, int(left / 0.5 * 255)))
            surface.blit(box, (max(2, panel.right - box.get_width()), y))
            y += step
