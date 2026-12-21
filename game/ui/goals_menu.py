"""All achievements with their progress."""

import pygame

from game.core.progression import Achievement
from game.core.sim import Simulation
from game.render.palette import LEAF, WOOD
from game.ui.widgets import Label, Panel, Row, ScrollList, Widget


class Bar(Widget):
    def __init__(self, offset, size, share):
        super().__init__(offset, size)
        self.share = share                     # function returning 0 to 1

    def draw(self, surface, skin, mouse) -> None:
        pygame.draw.rect(surface, WOOD[2], self.rect)
        filled = self.rect.copy()
        filled.width = int(self.rect.width * self.share())
        pygame.draw.rect(surface, LEAF[1], filled)


class GoalsMenu(Panel):
    def __init__(self, offset, size, sim: Simulation, on_close):
        super().__init__(offset, size, "Goals", on_close)
        self.progress = sim.progress
        width, height = size
        self.list = ScrollList((self.PAD, 34), (width - 2 * self.PAD, height - 41))
        self.set_children([
            Label((self.PAD, 21), lambda: f"{len(self.progress.done)} of "
                  f"{len(self.progress.achievements)} reached", WOOD[1]),
            self.list])
        self._shown = -1
        self.refresh()

    def refresh(self) -> None:
        """Unfinished goals first."""
        if len(self.progress.done) == self._shown:
            return
        self._shown = len(self.progress.done)
        goals = sorted(self.progress.achievements.values(),
                       key=lambda a: a.id in self.progress.done)
        self.list.set_rows([self._row(goal) for goal in goals])

    def _row(self, goal: Achievement) -> Row:
        progress, right = self.progress, self.list.view.width - 5
        done = goal.id in progress.done
        count = "Done" if done else lambda: f"{progress.progress(goal)}/{goal.goal}"
        return Row(33, [Label((5, 4), goal.name), Label((0, 4), count, WOOD[1], right=right),
                        Label((5, 15), goal.text, WOOD[1]),
                        Bar((5, 26), (right - 5, 3), lambda: progress.progress(goal) / goal.goal)],
                   active=lambda: done)
