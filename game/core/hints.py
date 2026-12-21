"""The short tutorial: a few cards, each done once a counter reaches its goal."""

import json
from dataclasses import dataclass
from pathlib import Path

from game.core.paths import resource_path
from game.core.progression import COUNTERS, HINT_COUNTERS
from game.core.sim import Simulation

HINTS_FILE = resource_path("data", "hints.json")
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
    def __init__(self, sim: Simulation, step: int | None = None):
        """`step` is how many cards are finished; None when the save does not say."""
        self.sim, self.cards = sim, load_hints()
        if not isinstance(step, int):
            step = len(self.cards) if sim.progress.counters["harvested"] >= EXPERIENCED else 0
        self.step = max(0, step)
        self._shown = -1           # once a card is up, spending gold does not hide it

    @property
    def current(self) -> Hint | None:
        while self.step < len(self.cards):
            hint = self.cards[self.step]
            if self.sim.progress.counters[hint.counter] < hint.goal:
                break
            self.step += 1
        else:
            return None
        if self.sim.economy.gold >= hint.gold:
            self._shown = self.step
        return hint if self._shown == self.step else None

    def skip(self) -> None:
        self.step += 1
