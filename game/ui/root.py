"""The whole UI: HUD, toolbar, one open menu, tooltips. It sees input before the world."""

import pygame

from game.core.offline import Summary
from game.core.sim import Simulation
from game.core.tile import Tile
from game.render.palette import CREAM, INK
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE
from game.ui.art import UiArt
from game.ui.away import AwayPanel
from game.ui.build_menu import BuildMenu
from game.ui.fella_menu import FellaMenu
from game.ui.game_menu import GameMenu, SaveInfo
from game.ui.goals_menu import GoalsMenu
from game.ui.hud import MARGIN, Hud
from game.ui.make_menu import MakeMenu
from game.ui.seed_menu import SeedMenu
from game.ui.shop import Shop
from game.ui.tools import WorldTools
from game.ui.widgets import Button, Container, Panel, Skin, draw_tooltip

MENU_WIDTH = 166
TOOLBAR_HEIGHT = 16
MENUS = ("Seeds", "Build", "Fellas", "Shop", "Goals", "Game")
BUTTON_WIDTH = 39


class GameUi:
    def __init__(self, sim: Simulation, item_sprites: dict[str, StackSprite],
                 saving: SaveInfo | None = None):
        self.sim, self.skin = sim, Skin()
        self.art = art = UiArt(sim, item_sprites)
        self.popup: Panel | None = None        # covers everything until it is closed
        self.hud = Hud(sim, art)
        self.tools = WorldTools(sim, self.hud.say)

        bar_y = INTERNAL_SIZE[1] - MARGIN - TOOLBAR_HEIGHT
        spot, size = (MARGIN, MARGIN), (MENU_WIDTH, bar_y - MARGIN - 3)
        self.menus: dict[str, Panel] = {
            "Seeds": SeedMenu(spot, size, sim, self.tools, art, lambda: self.open("Shop"),
                              self.close),
            "Build": BuildMenu(spot, size, sim, self.tools, art, self.close),
            "Fellas": FellaMenu(spot, size, sim, art, self.close),
            "Shop": Shop(spot, size, sim, self.tools, art, self.close),
            "Goals": GoalsMenu(spot, size, sim, self.close),
            "Game": GameMenu(spot, size, saving or SaveInfo(), self.skin.font, self.close),
            "Make": MakeMenu(spot, size, sim, art, self.close)}    # no toolbar button
        self.menu: str | None = None
        step = BUTTON_WIDTH + 2
        self.toolbar = Container((MARGIN, bar_y), (len(MENUS) * step - 2, TOOLBAR_HEIGHT), [
            Button((i * step, 0), (BUTTON_WIDTH, TOOLBAR_HEIGHT), name,
                   lambda n=name: self.toggle(n), active=lambda n=name: self.menu == n,
                   tip=f"{name} (key {i + 1})")
            for i, name in enumerate(MENUS)])
        self.toolbar.place(0, 0)

    # Menus

    def open(self, name: str) -> None:
        self.release()
        self.menu = name

    def close(self) -> None:
        self.release()
        self.menu = None

    def toggle(self, name: str) -> None:
        if self.menu == name:
            self.close()
        else:
            self.open(name)

    def open_fella(self, fella_id: int) -> None:
        self.menus["Fellas"].select(fella_id)
        self.open("Fellas")

    def open_building(self, building_id: str) -> None:
        """Recipes for a production building, the build menu for any other."""
        if building_id in self.sim.production:
            self.menus["Make"].show(building_id)
            self.open("Make")
        else:
            self.open("Build")

    def show_away(self, summary: Summary) -> None:
        self.popup = AwayPanel(self.sim, self.art, summary, self.close_popup)

    def close_popup(self) -> None:
        self.popup = None

    @property
    def layers(self) -> list[Container]:
        """Whatever can be used right now, topmost first."""
        return [self.popup] if self.popup else self._base_layers

    @property
    def _base_layers(self) -> list[Container]:
        menu = [self.menus[self.menu]] if self.menu else []
        return [*menu, self.toolbar, self.hud]

    # Input. Each returns True when the UI used it, so the world must not.

    def contains(self, pos) -> bool:
        if self.popup:
            return pos is not None
        return pos is not None and (self.hud.contains(pos) or any(
            layer.rect.collidepoint(pos) for layer in self.layers if layer is not self.hud))

    def click(self, pos) -> bool:
        if not self.contains(pos):
            return False
        any(layer.click(pos) for layer in self.layers)     # stops at the first that uses it
        return True

    def wheel(self, pos, steps: int) -> bool:
        if not self.contains(pos):
            return False
        any(layer.wheel(pos, steps) for layer in self.layers)
        return True

    def drag(self, pos) -> None:
        if pos is not None:
            for layer in self.layers:
                layer.drag(pos)

    def release(self) -> None:
        for layer in self.layers:
            layer.release()

    def back(self) -> None:
        """Right click or Esc: put the tool away, or else close the menu."""
        if self.popup:
            self.close_popup()
        elif not self.tools.cancel():
            self.close()

    # Drawing

    def update(self, seconds: float) -> None:
        self.hud.update(seconds)
        if self.menu == "Make" and self.menus["Make"].building_id not in self.sim.production:
            self.close()                       # it was demolished
        if self.menu:
            self.menus[self.menu].refresh()

    def draw(self, surface: pygame.Surface, mouse, hovered: Tile | None) -> None:
        for layer in self._base_layers:
            layer.draw(surface, self.skin, None if self.popup else mouse)
        if self.tools.status:
            self._draw_status(surface)
        if self.popup:
            self.popup.draw(surface, self.skin, mouse)
        if mouse is not None:
            tip = (next((t for layer in self.layers if (t := layer.tip_at(mouse))), "")
                   if self.contains(mouse) else self.world_tip(hovered))
            if tip:
                draw_tooltip(surface, self.skin, tip, mouse)

    def _draw_status(self, surface: pygame.Surface) -> None:
        """What is in hand, centered between the menu and the gold panel."""
        image = self.skin.font.render(f"{self.tools.status}\nRight-click to stop", CREAM)
        middle = (MARGIN + MENU_WIDTH + self.hud.panel.rect.x) // 2
        box = image.get_rect(midtop=(middle, MARGIN + 3)).inflate(8, 6)
        pygame.draw.rect(surface, INK, box, border_radius=2)
        surface.blit(image, (box.x + 4, box.y + 3))

    def world_tip(self, tile: Tile | None) -> str:
        if tile is None:
            return ""
        if self.tools.status:
            return self.tools.why_not(tile)
        building = self.sim.world.building_at(tile.x, tile.y)
        if building:
            if building.id in self.sim.production:
                return f"{building.type.name}\n{self.sim.production_status(building.id)}"
            return f"{building.type.name}\n{building.type.text}".strip()
        if tile.crop:
            crop = tile.crop
            lines = [f"{crop.type.name}, {100 * crop.progress // crop.type.grow_ticks}% grown"]
            lines += ["Ready to harvest"] * crop.ready
            lines += ["Needs water"] * crop.thirsty + ["Needs weeding"] * crop.weeds
            return "\n".join(lines)
        if tile.planned:
            name = self.sim.world.crops[tile.planned].name
            if not self.sim.can_afford_seed(tile.planned):
                return f"{name}: not enough gold for seeds"
            return f"{name}, waiting to be planted"
        return ""
