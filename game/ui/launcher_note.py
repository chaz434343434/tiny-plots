"""An optional note about the CC Game Launcher, which finds and updates all CC games.

Tiny Plots never needs it. The note shows only while the launcher is not on this PC (it keeps
its folder in %APPDATA%\\CCGameLauncher) and nobody chose "Not now", which hides it in every
CC game. Same rules as kit/cc_promo.py of the launcher.
"""

import os
import webbrowser
from pathlib import Path

from game.render.palette import WOOD
from game.ui.widgets import Button, Label, Panel

WIDTH = 218
PAGE = "https://github.com/chaz434343434/cc-game-launcher/releases/latest"
TITLE = "CC Game Launcher"
TEXT = "Get it: all the CC games in one place,\nwithout finding and downloading each\none yourself. Optional!"


def _appdata() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home())


def closed_file() -> Path:
    return _appdata() / "CC Games" / "launcher_note_closed"


def wanted() -> bool:
    return not (_appdata() / "CCGameLauncher").is_dir() and not closed_file().exists()


def never_again() -> None:
    try:
        closed_file().parent.mkdir(parents=True, exist_ok=True)
        closed_file().touch()
    except OSError:
        pass                                   # then it asks again next time; no harm


class LauncherNote(Panel):
    def __init__(self, on_close):
        super().__init__((0, 0), (WIDTH, 82), TITLE, on_close)

        def get() -> None:
            webbrowser.open(PAGE)
            on_close()

        def not_now() -> None:
            never_again()
            on_close()

        self.set_children([
            Label((self.PAD, 22), TEXT, WOOD[1]),
            Button((self.PAD, 58), (98, 16), "Get it", get, tip="Opens its download page"),
            Button((WIDTH - self.PAD - 98, 58), (98, 16), "Not now", not_now, tip="Not shown again, in any\nCC game")])
