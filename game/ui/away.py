"""The "While you were away" window shown after loading."""

from game.core.offline import Summary
from game.core.sim import Simulation
from game.render.palette import LEAF, WOOD
from game.render.viewport import INTERNAL_SIZE
from game.ui.art import UiArt
from game.ui.widgets import Button, Icon, Label, Panel

WIDTH, ROW, COLUMNS = 220, 15, 2


def duration(seconds: float) -> str:
    minutes = int(seconds // 60)
    if minutes < 1:
        return f"{int(seconds)} seconds"
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    if days:
        return f"{days}d {hours}h"
    return f"{hours}h {minutes}m" if hours else f"{minutes} minutes" if minutes > 1 else "1 minute"


class AwayPanel(Panel):
    def __init__(self, sim: Simulation, art: UiArt, summary: Summary, on_close):
        lines = [f"You were gone for {duration(summary.seconds)}."]
        if summary.counted < int(summary.seconds):
            lines.append(f"The fellas worked for the first {duration(summary.counted)}.")
        if summary.fellas:
            names = ", ".join(summary.fellas)
            lines.append(f"New here: {names}")
        if summary.goals:
            lines.append(f"Goals reached: {len(summary.goals)}")
        y = 22
        rows = [Label((self.PAD, y + 11 * i), line, WOOD[1]) for i, line in enumerate(lines)]
        y += 11 * len(lines) + 5
        rows += [Icon((self.PAD, y), (12, ROW), art.coin),
                 Label((26, y + 4), f"{summary.gold:+} gold", LEAF[0])]
        y += ROW
        width = (WIDTH - 2 * self.PAD) // COLUMNS
        items = summary.items.most_common()
        for i, (item_id, n) in enumerate(items):
            left, top = self.PAD + i % COLUMNS * width, y + i // COLUMNS * ROW
            rows += [Icon((left, top), (12, ROW), art.items[item_id]),
                     Label((left + 19, top + 4), f"{n} {sim.economy.items[item_id].name}")]
        if not items:
            rows.append(Label((26, y + 4), "Nothing new was made", WOOD[1]))
        y += ROW * max(1, -(-len(items) // COLUMNS)) + 6
        rows.append(Button(((WIDTH - 80) // 2, y), (80, 16), "Welcome back", on_close))
        height = y + 16 + self.PAD
        screen_w, screen_h = INTERNAL_SIZE
        super().__init__(((screen_w - WIDTH) // 2, (screen_h - height) // 2), (WIDTH, height),
                         "While you were away", on_close)
        self.set_children(rows)
        self.place(0, 0)
