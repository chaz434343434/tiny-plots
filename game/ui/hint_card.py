"""The tutorial card above the toolbar."""

from game.core.hints import Hints
from game.render.palette import WOOD
from game.ui.font import PixelFont
from game.ui.widgets import Button, Label, Panel

WIDTH = 212


class HintCard(Panel):
    def __init__(self, hints: Hints, font: PixelFont):
        super().__init__((0, 0), (WIDTH, 60))
        self.hints, self.font = hints, font
        self._shown, self.usual = None, (0, 0)

    def refresh(self, left: int, right: int, bottom: int) -> bool:
        """Stand centered between left and right. False when there is nothing to show."""
        hint = self.hints.current
        if hint is None:
            return False
        lines = self.font.wrap(hint.text, WIDTH - 2 * self.PAD)
        height = 27 + 10 * (lines.count("\n") + 1)
        spot = ((left + right - WIDTH) // 2, bottom - height)
        if (hint, spot) != self._shown:
            self._shown = hint, spot
            self.offset, self.rect.size = spot, (WIDTH, height)
            self.usual, self.hold = spot, height
            self.set_children([
                Label((self.PAD, 8), hint.title),
                Label((0, 8), f"{self.hints.step + 1} of {len(self.hints.cards)}", WOOD[1],
                      right=WIDTH - self.PAD - 52),
                Label((self.PAD, 21), lines, WOOD[1]),
                Button((WIDTH - self.PAD - 46, 5), (46, 13), "Got it", self.hints.skip,
                       tip="Go to the next hint")])
            self.place(0, 0)
        return True
