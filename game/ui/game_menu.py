"""Where the farm is saved, and a button to save it right now."""

import time
from collections.abc import Callable
from pathlib import Path

from game.render.palette import CLAY, WOOD
from game.settings import Settings
from game.ui.away import duration
from game.ui.font import PixelFont
from game.ui.screens import every
from game.ui.widgets import Button, Label, Panel
from game.updates import READY


class SaveInfo:
    """What the menu needs to know about saving. Without a folder nothing is saved."""

    def __init__(self, folder: Path | None = None, save: Callable[[], object] = lambda: None):
        self.folder, self.save = folder, save
        self.saved_at: float | None = None     # time.time() of the last save
        self.problem = ""

    @property
    def status(self) -> str:
        if self.folder is None:
            return "Saving is off"
        if self.problem:
            return "The last save failed!"
        if self.saved_at is None:
            return "Not saved yet"
        return f"Saved {duration(max(0, time.time() - self.saved_at))} ago"


def wrap(text: str, width: int, font: PixelFont) -> str:
    """Break anywhere, because file paths have no spaces to break at."""
    lines = [""]
    for letter in text:
        if font.width(lines[-1] + letter) > width:
            lines.append("")
        lines[-1] += letter
    return "\n".join(lines)


class GameMenu(Panel):
    def __init__(self, offset, size, info: SaveInfo, font: PixelFont, settings: Settings,
                 guide, options, report_bug, pause, on_close, updater=None, restart=None):
        super().__init__(offset, size, "Game", on_close)
        inner = size[0] - 2 * self.PAD
        folder = wrap(str(info.folder), inner, font) if info.folder else "Nowhere"
        update = ([Button((self.PAD, size[1] - 97), (inner, 15), lambda: updater.text,
                          lambda: restart() if updater.state == READY else updater.check(),
                          lambda: updater.can_press,
                          tip="New versions keep your farm")]
                  if updater else [])          # not when run from source
        self.set_children([
            *update,
            Label((self.PAD, 24), lambda: info.status, lambda: CLAY[0] if info.problem else WOOD[1]),
            Button((self.PAD, 37), (inner, 15), "Save now", info.save,
                   lambda: info.folder is not None),
            Label((self.PAD, 58), lambda: f"It also saves every {every(settings.autosave)}\n"
                                          "and when you quit.", WOOD[1]),
            Label((self.PAD, 86), "Your farm is stored in:"),
            Label((self.PAD, 98), folder, WOOD[1]),
            *(Button((self.PAD, size[1] - 79 + 18 * i), (inner, 15), text, action, tip=tip)
              for i, (text, action, tip) in enumerate((
                  ("Guide", guide, "All crops, recipes and\nfellas (key G)"),
                  ("Settings", options, "Sound, window and more"),
                  ("Report a bug", report_bug, "Writes a file with details\nthat you can send"),
                  ("Pause", pause, "Also with Esc"))))])
