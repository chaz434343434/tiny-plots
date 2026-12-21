"""Counters of what the player has done, and achievements that watch them."""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from game.core.paths import resource_path

ACHIEVEMENTS_FILE = resource_path("data", "achievements.json")

# Everything data/achievements.json may use as a counter.
COUNTERS = ("harvested", "weeds_pulled", "gold_earned", "land_bought", "crops_unlocked",
            "decorations_placed", "fellas_owned", "products_made")
# Only for the tutorial in data/hints.json.
HINT_COUNTERS = ("plots_marked", "jobs_changed", "sell_buttons")


@dataclass(frozen=True)
class Achievement:
    id: str
    name: str
    text: str
    counter: str
    goal: int


def load_achievements(path: Path = ACHIEVEMENTS_FILE) -> dict[str, Achievement]:
    data = json.loads(path.read_text(encoding="utf-8"))
    achievements = {key: Achievement(id=key, **fields) for key, fields in data.items()}
    for a in achievements.values():
        if a.counter not in COUNTERS or a.goal < 1:
            raise ValueError(f"achievement {a.id!r}: bad counter or goal")
    return achievements


class Progression:
    def __init__(self, achievements: dict[str, Achievement] | None = None):
        self.achievements = load_achievements() if achievements is None else achievements
        self.counters: Counter[str] = Counter()
        self.done: list[str] = []              # achievement ids, in the order they were reached

    def add(self, counter: str, n: int = 1) -> None:
        self.set(counter, self.counters[counter] + n)

    def set(self, counter: str, value: int) -> None:
        if counter not in COUNTERS + HINT_COUNTERS:
            raise KeyError(counter)
        if value == self.counters[counter]:
            return
        self.counters[counter] = value
        for a in self.achievements.values():
            if a.counter == counter and value >= a.goal and a.id not in self.done:
                self.done.append(a.id)

    def progress(self, achievement: Achievement) -> int:
        """How far along, never more than the goal. Finished ones stay finished."""
        if achievement.id in self.done:
            return achievement.goal
        return min(self.counters[achievement.counter], achievement.goal)
