"""Always-visible info: gold, stored items, sell buttons and gold toasts."""

import pygame

from game.core.sim import Simulation
from game.render.palette import CREAM, INK, LEAF, STRAW, WOOD
from game.render.stack import ASSETS, StackSprite
from game.render.viewport import INTERNAL_SIZE

MARGIN = 4
ROW = 13
PANEL_WIDTH = 76
TOAST_SECONDS = 1.6


class Hud:
    def __init__(self, sim: Simulation, font: pygame.font.Font, item_sprites: dict[str, StackSprite]):
        self.sim, self.font = sim, font
        self.coin = pygame.image.load(ASSETS / "ui" / "coin.png")
        # HUD icons are the same stacks that lie on the ground.
        self.icons = {item_id: sprite.bake()[0] for item_id, sprite in item_sprites.items()}
        self.seen_earned = sim.economy.earned
        self.toasts: list[list] = []           # [text, seconds left]
        right, bottom = INTERNAL_SIZE[0] - MARGIN, INTERNAL_SIZE[1] - MARGIN
        self.sell_button = pygame.Rect(right - PANEL_WIDTH, bottom - 30, PANEL_WIDTH, 14)
        self.auto_button = pygame.Rect(right - PANEL_WIDTH, bottom - 14, PANEL_WIDTH, 14)

    @property
    def panel(self) -> pygame.Rect:
        rows = 1 + len(self.sim.economy.storage.items())
        return pygame.Rect(INTERNAL_SIZE[0] - MARGIN - PANEL_WIDTH, MARGIN,
                           PANEL_WIDTH, rows * ROW + 4)

    def contains(self, pos: tuple[int, int] | None) -> bool:
        """Whether the HUD covers this point, so the world must ignore it."""
        return pos is not None and any(
            rect.collidepoint(pos) for rect in (self.panel, self.sell_button, self.auto_button))

    def click(self, pos: tuple[int, int] | None) -> bool:
        """Handle a left click. Returns True if the HUD used it."""
        if not self.contains(pos):
            return False
        if self.sell_button.collidepoint(pos):
            self.sim.sell_all()
        elif self.auto_button.collidepoint(pos):
            self.sim.economy.auto_sell = not self.sim.economy.auto_sell
        return True

    def update(self, seconds: float) -> None:
        gained = self.sim.economy.earned - self.seen_earned
        if gained > 0:
            self.toasts.append([f"+{gained} gold", TOAST_SECONDS])
            self.seen_earned = self.sim.economy.earned
        for toast in self.toasts:
            toast[1] -= seconds
        self.toasts = [toast for toast in self.toasts if toast[1] > 0][-4:]

    def draw(self, surface: pygame.Surface, mouse: tuple[int, int] | None) -> None:
        economy, panel = self.sim.economy, self.panel
        pygame.draw.rect(surface, INK, panel, border_radius=2)
        self._row(surface, panel, 0, self.coin, f"{economy.gold}", STRAW[2])
        for i, (item_id, n) in enumerate(economy.storage.items(), start=1):
            self._row(surface, panel, i, self.icons[item_id], f"{n}", CREAM)

        can_sell = self.sim.can_sell and economy.storage.total > 0
        self._button(surface, self.sell_button, "Sell all", mouse, WOOD[1], can_sell)
        state = "on" if economy.auto_sell else "off"
        self._button(surface, self.auto_button, f"Auto-sell: {state}", mouse,
                     LEAF[0] if economy.auto_sell else WOOD[0], True)

        y = panel.bottom + 3
        for text, left in reversed(self.toasts):
            image = self.font.render(text, False, STRAW[2], INK)
            image.set_alpha(min(255, int(left / 0.5 * 255)))
            surface.blit(image, (panel.right - image.get_width(), y))
            y += 12

    def _row(self, surface, panel, index, icon, text, color) -> None:
        middle = panel.y + 2 + index * ROW + ROW // 2
        surface.blit(icon, icon.get_rect(center=(panel.x + 10, middle)))
        label = self.font.render(text, False, color)
        surface.blit(label, (panel.right - 4 - label.get_width(),
                             middle - label.get_height() // 2 + 1))

    def _button(self, surface, rect, text, mouse, color, enabled) -> None:
        hovered = enabled and mouse is not None and rect.collidepoint(mouse)
        pygame.draw.rect(surface, color if enabled else INK, rect, border_radius=2)
        pygame.draw.rect(surface, CREAM if hovered else INK, rect, 1, border_radius=2)
        label = self.font.render(text, False, CREAM if enabled else WOOD[2])
        surface.blit(label, label.get_rect(center=(rect.centerx, rect.centery + 1)))
