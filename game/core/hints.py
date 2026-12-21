"""The short tutorial: a few cards, each done once a counter reaches its goal."""

import json
from dataclasses import dataclass
from pathlib import Path

from game.core.paths import resource_path
from game.core.progression import COUNTERS, HINT_COUNTERS
from game.core.sim import Simulation

HINTS_FILE = resource_path("data", "hints.json")
AUTOMATIC = {"products_made"}               # these go up without the player doing anything
EXPERIENCED = 50           # harvests after which a farm from before the tutorial skips it


@dataclass(frozen=True)
class Hint:
    title: str
    text: str
    counter: str
    goal: int
    gold: int                      # shown once the player has had this much


def load_hints(path: Path = HINTS_FILE) -> list[Hint]:
    hints = [Hint(**entry) for entry in json.loads(path.read_text(encoding="utf-8"))]
    for hint in hints:
        if hint.counter not in COUNTERS + HINT_COUNTERS or hint.goal < 1:
            raise ValueError(f"hint {hint.title!r}: bad counter or goal")
    return hints


class Hints:
    def __init__(self, sim: Simulation, step: int | None = None, base: int | None = None):
        """`step` is how many cards are finished; None when the save does not say.
        `base` is only set after a restart: what the card's counter was when it came up."""
        self.sim, self.cards = sim, load_hints()
        if not isinstance(step, int):
            step = len(self.cards) if sim.progress.counters["harvested"] >= EXPERIENCED else 0
        self.step = max(0, step)
        self.base = base if type(base) is int else None
        self._shown = -1           # once a card is up, spending gold does not hide it

    @property
    def current(self) -> Hint | None:
        while self.step < len(self.cards):
            hint = self.cards[self.step]
            if not self._done(hint):
                break
            self.skip()
        else:
            return None
        if self.sim.economy.gold >= hint.gold:
            self._shown = self.step
        return hint if self._shown == self.step else None

    def _done(self, hint: Hint) -> bool:
        count = self.sim.progress.counters[hint.counter]
        if self.base and hint.counter in AUTOMATIC:
            return False           # already running by itself: wait for "Got it"
        return count - (self.base or 0) >= hint.goal

    def skip(self) -> None:
        self._go_to(self.step + 1)

    def restart(self) -> None:
        """Show every card again; only what the player does from now on counts."""
        self.base, self._shown = 0, -1
        self._go_to(0)

    def _go_to(self, step: int) -> None:
        self.step = step
        if self.base is not None and step < len(self.cards):
            self.base = self.sim.progress.counters[self.cards[step].counter]
