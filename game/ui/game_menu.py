"""Where the farm is saved, and a button to save it right now."""

import time
from collections.abc import Callable
from pathlib import Path

from game.render.palette import CLAY, WOOD
from game.ui.away import duration
from game.ui.font import PixelFont
from game.ui.widgets import Button, Label, Panel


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
    def __init__(self, offset, size, info: SaveInfo, font: PixelFont, on_close):
        super().__init__(offset, size, "Game", on_close)
        inner = size[0] - 2 * self.PAD
        folder = wrap(str(info.folder), inner, font) if info.folder else "Nowhere"
        self.set_children([
            Label((self.PAD, 24), lambda: info.status, lambda: CLAY[0] if info.problem else WOOD[1]),
            Button((self.PAD, 37), (inner, 15), "Save now", info.save,
                   lambda: info.folder is not None),
            Label((self.PAD, 58), "It also saves every minute\nand when you quit.", WOOD[1]),
            Label((self.PAD, 86), "Your farm is stored in:"),
            Label((self.PAD, 98), folder, WOOD[1])])
