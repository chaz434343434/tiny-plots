"""The whole UI: HUD, toolbar, one open menu, tooltips. It sees input before the world."""

from collections.abc import Callable

import pygame

from game.core.hints import Hints
from game.core.offline import Summary
from game.core.sim import Simulation
from game.core.tile import Tile
from game.render.palette import CREAM, INK
from game.render.stack import StackSprite
from game.render.viewport import INTERNAL_SIZE
from game.settings import Settings
from game.ui.art import UiArt
from game.ui.away import AwayPanel
from game.ui.build_menu import BuildMenu
from game.ui.fella_menu import FellaMenu
from game.ui.game_menu import GameMenu, SaveInfo
from game.ui.goals_menu import GoalsMenu
from game.ui.guide import GuidePanel
from game.ui.hint_card import HintCard
from game.ui.hud import MARGIN, WIDTH, Hud
from game.ui import launcher_note
from game.ui.make_menu import MakeMenu
from game.ui.movable import Loose, Mover
from game.ui.screens import (LAUNCHER, Actions, ButtonColumn, NewFarmQuestion, PauseMenu,
                             SettingsPanel, TitleScreen, nothing)
from game.ui.seed_menu import SeedMenu
from game.ui.shop import Shop
from game.ui.tools import Tool, WorldTools
from game.ui.widgets import Button, Container, Panel, Skin, Widget, draw_tooltip

MENU_WIDTH = 166
TOOLBAR_HEIGHT = 16
MENUS = ("Seeds", "Build", "Fellas", "Shop", "Goals", "Game")
BUTTON_WIDTH = 44
DIM = 110                  # how much the farm darkens while paused, of 255


class GameUi:
    def __init__(self, sim: Simulation, item_sprites: dict[str, StackSprite],
                 saving: SaveInfo | None = None, settings: Settings | None = None,
                 actions: Actions | None = None, hints: Hints | None = None,
                 sound: Callable[[str], object] = lambda name: None, updater=None):
        self.sim, self.skin, self.sound = sim, Skin(), sound
        self.art = UiArt(sim, item_sprites)
        self.saving, self.settings = saving or SaveInfo(), settings or Settings()
        self.mover = Mover(self.settings)
        self.updater = updater
        self.actions = actions or Actions()
        self.popups: list[Panel] = []          # the last one covers everything until closed
        self.hud = Hud(sim, self.art, sound)
        self.tools = WorldTools(sim, self.hud.say)
        self.hint_card = HintCard(hints, self.skin.font) if hints else None
        self.hint_shown = False
        self.resting = False       # on the desktop, nobody is looking: show only the farm
        self.dims = True           # darken the farm behind the pause menu
        self.menu: str | None = None
        self.menus: dict[str, Panel] = {}
        self._dim: pygame.Surface | None = None
        self.home = pygame.Rect((0, 0), INTERNAL_SIZE)
        self.resize(INTERNAL_SIZE)

    def resize(self, screen: tuple[int, int], home: pygame.Rect | None = None) -> None:
        """Lay everything out for a screen of this size, in menu pixels. `home` is the part
        with the farm, where things are until dragged elsewhere (the whole screen if None)."""
        sim, art, old = self.sim, self.art, self.menus
        self.size, self._dim = screen, None
        self.home = home = pygame.Rect(home or ((0, 0), screen))
        self.hud.resize(home.size)
        self.hud.floor = screen[1]
        bar_y = home.height - MARGIN - TOOLBAR_HEIGHT
        spot, size = (MARGIN, MARGIN), (MENU_WIDTH, bar_y - MARGIN - 3)
        self.menus = {
            "Seeds": SeedMenu(spot, size, sim, self.tools, art, lambda: self.open("Shop"),
                              self.close),
            "Build": BuildMenu(spot, size, sim, self.tools, art, self.close),
            "Fellas": FellaMenu(spot, size, sim, art, self.close),
            "Shop": Shop(spot, size, sim, self.tools, art, self.close),
            "Goals": GoalsMenu(spot, size, sim, self.close),
            "Game": GameMenu(spot, size, self.saving, self.skin.font, self.settings,
                             self.show_guide, self.show_settings,
                             self.actions.report_bug, self.show_pause, self.close,
                             self.updater, self.actions.restart),
            "Make": MakeMenu(spot, size, sim, art, self.close)}    # no toolbar button
        if old:
            self.menus["Fellas"].select(old["Fellas"].selected)
            if old["Make"].building_id in sim.production:
                self.menus["Make"].show(old["Make"].building_id)
        step = BUTTON_WIDTH + 2
        self.usual_menu = spot
        self.usual_bar = [(MARGIN + i * step, bar_y) for i in range(len(MENUS))]
        self.toolbar = Loose((0, 0), screen, [
            Button(self.usual_bar[i], (BUTTON_WIDTH, TOOLBAR_HEIGHT), name,
                   lambda n=name: self.toggle(n), active=lambda n=name: self.menu == n,
                   tip=f"{name} (key {i + 1})")
            for i, name in enumerate(MENUS)])
        self.toolbar.place(0, 0)
        for popup in self.popups:
            self._center(popup)
        self.arrange()

    def _center(self, popup: Panel) -> None:
        popup.center(self.home.size)
        popup.offset = popup.offset[0] + self.home.x, popup.offset[1] + self.home.y
        popup.place(0, 0)

    # Dragging things to another place

    def _pieces(self):
        """(name in the settings, widget, usual place) of everything that can be dragged."""
        yield from self.hud.pieces()
        for name, button, usual in zip(MENUS, self.toolbar.children, self.usual_bar):
            yield f"button {name}", button, usual
        for name, menu in self.menus.items():
            yield f"menu {name}", menu, self.usual_menu
        if self.hint_card and self.hint_shown:
            usual, height = self.hint_card.usual, self.hint_card.rect.height
            if self.home.top >= height + 2 * MARGIN:           # free screen above the farm
                usual = usual[0], -height - MARGIN
            yield "hint", self.hint_card, usual
        for popup in self.popups:
            if popup.grip:
                yield (f"window {type(popup).__name__}", popup,
                       tuple((room - length) // 2 for room, length
                             in zip(self.home.size, popup.rect.size)))

    def arrange(self) -> None:
        self.mover.arrange(self._pieces(), self.home, self.size)

    def _piece_at(self, pos) -> tuple[str, Widget] | None:
        """What the mouse would drag from here."""
        if pos is None or not self.contains(pos):
            return None
        if self.popup and not self.popup.grip:
            return None
        names = {id(piece): name for name, piece, _ in self._pieces()}
        for layer in self.layers:
            for piece in (layer.children if isinstance(layer, Loose) else [layer]):
                if piece.rect.collidepoint(pos):           # the topmost one, or none at all
                    return ((names[id(piece)], piece) if self.mover.can_hold(piece, pos) else None)
        return None

    def grab(self, pos) -> bool:
        """The mouse went down. True when this may become a drag; then `drop` decides."""
        found = self._piece_at(pos)
        if found:
            self.mover.grab(*found, pos)
        return found is not None

    def drop(self) -> None:
        """The mouse went up: a piece stays where it is now, or gets its click after all."""
        clicked = self.mover.drop(self.home)
        if clicked is not None:
            self.click(clicked)

    def on_grip(self, pos) -> bool:
        """The mouse is over the dots of something, or drags it."""
        if self.mover.held:
            return self.mover.held.moved
        found = self._piece_at(pos)
        return bool(found) and found[1].grip_spot.inflate(4, 4).collidepoint(pos)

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
        self.show(AwayPanel(self.sim, self.art, summary, self.close_popup))

    # Popups

    @property
    def popup(self) -> Panel | None:
        return self.popups[-1] if self.popups else None

    @property
    def paused(self) -> bool:
        return any(popup.pauses for popup in self.popups)

    @property
    def on_title(self) -> bool:
        return any(popup.is_title for popup in self.popups)

    def show(self, popup: Panel) -> None:
        self.release()
        self._center(popup)
        popup.grip = not popup.is_title and bool(popup.fixed)      # held by the title
        self.popups.append(popup)
        self.arrange()

    def close_popup(self) -> None:
        self.release()
        self.popups.pop()

    def close_popups(self) -> None:
        self.release()
        self.popups.clear()

    def show_title(self, has_farm: bool, message: str = "") -> None:
        self.close_popups()
        self.close()
        self.tools.cancel()
        title = TitleScreen(has_farm, self.actions, self.ask_new_farm, self.show_settings,
                            self.show_guide, self._launcher())
        title.message = message
        self.show(title)

    def ask_new_farm(self) -> None:
        self.show(NewFarmQuestion(self.actions.new_farm, self.close_popup))

    def show_pause(self) -> None:
        self.show(PauseMenu(self.actions, self.close_popup, self.show_settings, self.show_guide,
                            self._launcher()))

    def _launcher(self):
        """Opens the note about the CC Game Launcher, if it should be offered at all."""
        return self.show_launcher_note if launcher_note.wanted() else None

    def show_launcher_note(self) -> None:
        def close() -> None:
            self.close_popup()
            if not launcher_note.wanted() and isinstance(self.popup, ButtonColumn):
                self.popup.drop(LAUNCHER)          # "Not now" was chosen
        self.show(launcher_note.LauncherNote(close))

    def show_settings(self) -> None:
        self.show(SettingsPanel(self.settings, self.close_popup,
                                self.hint_card.hints.restart if self.hint_card else nothing))

    def show_guide(self) -> None:
        self.show(GuidePanel(self.sim, self.art, self.close_popup))

    @property
    def layers(self) -> list[Container]:
        """Whatever can be used right now, topmost first."""
        return [self.popup] if self.popup else self._base_layers

    @property
    def _base_layers(self) -> list[Container]:
        if self.resting:
            return []
        menu = [self.menus[self.menu]] if self.menu else []
        card = [self.hint_card] if self.hint_shown else []
        return [*menu, self.toolbar, *card, self.hud]

    # Input. Each returns True when the UI used it, so the world must not.

    def contains(self, pos) -> bool:
        if self.popup:
            return pos is not None
        return pos is not None and any(
            layer.contains(pos) if isinstance(layer, Loose) else layer.rect.collidepoint(pos)
            for layer in self.layers)

    def click(self, pos) -> bool:
        if not self.contains(pos):
            return False
        target = next((widget for layer in self.layers for widget, rect in layer.hit_boxes()
                       if rect.collidepoint(pos)), None)
        if target:
            works = not isinstance(target, Button) or target.enabled()
            self.sound("click" if works else "nope")
        any(layer.click(pos) for layer in self.layers)     # stops at the first that uses it
        return True

    def wheel(self, pos, steps: int) -> bool:
        if not self.contains(pos):
            return False
        any(layer.wheel(pos, steps) for layer in self.layers)
        return True

    def drag(self, pos) -> None:
        if pos is not None:
            self.mover.drag(pos, self.size)
            for layer in self.layers:
                layer.drag(pos)

    def release(self) -> None:
        for layer in self.layers:
            layer.release()

    def back(self) -> bool:
        """Right click or Esc: put the tool away, or else close the menu.
        False when there was nothing to do."""
        if self.popup:
            if not self.popup.is_title:
                self.close_popup()
            return True
        if self.tools.cancel():
            return True
        was_open = self.menu is not None
        self.close()
        return was_open

    # Drawing

    def update(self, seconds: float) -> None:
        self.hud.update(seconds)
        if self.menu == "Make" and self.menus["Make"].building_id not in self.sim.production:
            self.close()                       # it was demolished
        if self.menu:
            self.menus[self.menu].refresh()
        # On the desktop, land for sale needs the room of the card.
        crowded = not self.dims and self.tools.tool is Tool.LAND
        self.hint_shown = bool(
            self.hint_card and self.settings.hints and not crowded and self.hint_card.refresh(
                MARGIN + MENU_WIDTH, self.home.width - MARGIN - WIDTH, self.usual_bar[0][1] - 4))
        self.arrange()

    def draw(self, surface: pygame.Surface, mouse, hovered: Tile | None) -> None:
        if not self.on_title:
            for layer in reversed(self._base_layers):      # the first one gets the clicks
                layer.draw(surface, self.skin, None if self.popup else mouse)
            if self.tools.status:
                self._draw_status(surface)
            if self.paused and self.dims:
                if self._dim is None:
                    self._dim = pygame.Surface(self.size)
                    self._dim.fill(INK)
                    self._dim.set_alpha(DIM)
                surface.blit(self._dim, (0, 0))
        if self.popup:
            self.popup.draw(surface, self.skin, mouse)
        if mouse is not None:
            if self.on_grip(mouse):
                tip = "Drag to move"
            elif self.contains(mouse):
                tip = next((t for layer in self.layers if (t := layer.tip_at(mouse))), "")
            else:
                tip = self.world_tip(hovered)
            if tip and not self.mover.held:
                draw_tooltip(surface, self.skin, tip, mouse)

    def _draw_status(self, surface: pygame.Surface) -> None:
        """What is in hand, centered between the menu and the gold panel."""
        keys = "R: rotate   Right-click: stop" if self.tools.ghost else "Right-click to stop"
        image = self.skin.font.render(f"{self.tools.status}\n{keys}", CREAM)
        middle = self.home.x + (MARGIN + MENU_WIDTH + self.home.width - MARGIN - WIDTH) // 2
        box = image.get_rect(midtop=(middle, self.home.y + MARGIN + 3)).inflate(8, 6)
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
