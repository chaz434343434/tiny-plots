"""Title screen, pause menu, settings and the question before a new farm."""

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from game.render.palette import CREAM, INK, STRAW, WOOD
from game.settings import AUTOSAVE_CHOICES, DESKTOP_SIZES, MENU_SIZES, Settings
from game.ui.widgets import Button, Checkbox, Label, Panel, Slider
from game.version import VERSION


def nothing() -> None:
    pass


@dataclass
class Actions:
    """What the menus can ask the app to do."""
    play: Callable[[], object] = nothing
    new_farm: Callable[[], object] = nothing
    to_title: Callable[[], object] = nothing
    quit: Callable[[], object] = nothing
    report_bug: Callable[[], object] = nothing
    restart: Callable[[], object] = nothing            # into the version that was downloaded


def every(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} seconds"
    return "minute" if seconds == 60 else f"{seconds // 60} minutes"


class ButtonColumn(Panel):
    WIDTH, STEP = 120, 19

    def drop(self, text: str) -> None:
        """Take a button away, and close the gap."""
        gone = next((b for b in self.children if getattr(b, "text", None) == text), None)
        if gone is None:
            return
        self.children = [b for b in self.children if b is not gone]
        self.fixed = [b for b in self.fixed if b is not gone]
        for button in self.children:
            if button.offset[1] > gone.offset[1]:
                button.offset = button.offset[0], button.offset[1] - self.STEP
        self.rect.height -= self.STEP
        self.offset = self.offset[0], self.offset[1] + self.STEP // 2
        self.place(0, 0)

    def __init__(self, title: str, buttons: list[tuple[str, Callable]], on_close=None):
        top = 22 if title else self.PAD
        super().__init__((0, 0), (self.WIDTH, top + self.STEP * len(buttons) + self.PAD - 3),
                         title, on_close)
        self.set_children([Button((self.PAD, top + i * self.STEP), (self.WIDTH - 2 * self.PAD, 16),
                                  text, action) for i, (text, action) in enumerate(buttons)])


LAUNCHER = "CC Game Launcher"


def launcher_button(show) -> list:
    """The way to the optional note about the launcher, while there is one to show."""
    return [(LAUNCHER, show)] if show else []


class TitleScreen(ButtonColumn):
    pauses, is_title = True, True

    def __init__(self, has_farm: bool, actions: Actions, new_farm, settings, guide,
                 launcher=None):
        buttons = [("Continue" if has_farm else "Start farming", actions.play)]
        if has_farm:
            buttons.append(("New farm", new_farm))
        super().__init__("", buttons + [("Guide", guide), ("Settings", settings),
                                        *launcher_button(launcher), ("Quit", actions.quit)])
        self.message = ""
        self._logo: pygame.Surface | None = None

    def draw(self, surface, skin, mouse) -> None:
        super().draw(surface, skin, mouse)
        if self._logo is None:
            dark, light = (skin.font.render("Tiny Plots", c) for c in (INK, STRAW[2]))
            small = pygame.Surface((dark.get_width() + 2, dark.get_height() + 2), pygame.SRCALPHA)
            for x in range(3):
                for y in range(3):
                    small.blit(dark, (x, y))
            small.blit(light, (1, 1))
            self._logo = pygame.transform.scale_by(small, 4)
        surface.blit(self._logo, self._logo.get_rect(midbottom=(self.rect.centerx, self.rect.y - 8)))
        version = skin.font.render(VERSION, CREAM)
        corner = surface.get_width() - 4, surface.get_height() - 4
        surface.blit(version, version.get_rect(bottomright=corner))
        if self.message:
            image = skin.font.render(self.message, CREAM)
            box = image.get_rect(midtop=(self.rect.centerx, self.rect.bottom + 6)).inflate(8, 6)
            pygame.draw.rect(surface, INK, box, border_radius=2)
            surface.blit(image, (box.x + 4, box.y + 3))


class PauseMenu(ButtonColumn):
    pauses = True

    def __init__(self, actions: Actions, close, settings, guide, launcher=None):
        super().__init__("Paused", [("Resume", close), ("Guide", guide), ("Settings", settings),
                                    ("Title screen", actions.to_title), *launcher_button(launcher),
                                    ("Quit", actions.quit)], close)


class NewFarmQuestion(Panel):
    def __init__(self, yes, no):
        super().__init__((0, 0), (196, 78), "Start a new farm?")
        self.set_children([
            Label((self.PAD, 22), "Your farm is kept in the folder\n\"old_farms\", next to your saves.",
                  WOOD[1]),
            Button((self.PAD, 54), (88, 16), "New farm", yes),
            Button((101, 54), (88, 16), "Cancel", no)])


class SettingsPanel(Panel):
    def __init__(self, settings: Settings, on_close, restart_tutorial=nothing):
        width = 220
        super().__init__((0, 0), (width, 249), "Settings", on_close)
        self.settings, self.restart_tutorial, self.restarted = settings, restart_tutorial, False
        inner = width - 2 * self.PAD
        rows, y = [], 23
        for text, name in (("Volume", "master"), ("Music", "music"), ("Sounds", "sfx")):
            rows += [Label((self.PAD, y + 1), text),
                     Slider((70, y), (108, 10), lambda n=name: getattr(settings, n),
                            lambda value, n=name: setattr(settings, n, value)),
                     Label((0, y + 1), lambda n=name: f"{getattr(settings, n):.0%}", WOOD[1],
                           right=width - self.PAD)]
            y += 15
        y += 3
        for text, name, tip in (
                ("Live on the desktop", "desktop", "No window: just your farm on\nyour screen. Drag it anywhere"),
                ("Stay above other windows", "on_top", "For the farm on the desktop"),
                ("Full screen", "fullscreen", "Key: F11"),
                ("Reduced motion", "reduced_motion", "No swaying plants, ripples\nor flying particles"),
                ("Tutorial hints", "hints", "The cards for new farmers"),
                ("Update by itself", "auto_update", "Gets new versions from GitHub.\nThey start with the next launch")):
            rows.append(Checkbox((self.PAD, y), text, lambda n=name: getattr(settings, n),
                                 lambda n=name: setattr(settings, n, not getattr(settings, n)),
                                 inner, tip))
            y += 14
        y += 5
        half = inner // 2 - 1
        rows += [Button((self.PAD, y), (half, 16),
                        lambda: "Restarted!" if self.restarted else "Restart tutorial",
                        self._restart, lambda: not self.restarted,
                        tip="Shows all cards again.\nYour farm stays as it is"),
                 Button((width - self.PAD - half, y), (half, 16), "Put buttons back",
                        self._reset_layout, lambda: bool(settings.layout),
                        tip="Buttons and menus go back to\nwhere they were at first")]
        y += 19
        rows += [Button((self.PAD, y), (half, 16), lambda: f"Farm: {settings.desktop_size}",
                        lambda: self._next("desktop_size", DESKTOP_SIZES),
                        tip="Size of the farm on the desktop"),
                 Button((width - self.PAD - half, y), (half, 16),
                        lambda: f"Menus: {settings.menu_size}",
                        lambda: self._next("menu_size", MENU_SIZES),
                        tip="Smaller menus leave more room\non big screens"),
                 Button((self.PAD, y + 19), (inner, 16),
                        lambda: f"Save every {every(settings.autosave)}",
                        lambda: self._next("autosave", AUTOSAVE_CHOICES)),
                 Button((self.PAD, y + 42), (inner, 16), "Done", on_close)]
        self.set_children(rows)

    def _restart(self) -> None:
        self.restart_tutorial()
        self.settings.hints = self.restarted = True

    def _reset_layout(self) -> None:
        self.settings.layout = {}

    def _next(self, name: str, choices: tuple) -> None:
        now = choices.index(getattr(self.settings, name))
        setattr(self.settings, name, choices[(now + 1) % len(choices)])
