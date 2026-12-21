"""Crops: their data and how they grow.

- A crop only grows while it is watered and free of weeds.
- One watering lasts grow_seconds / water_needed, so a well-kept crop needs
  exactly water_needed waterings. Water keeps draining while weeds hold it back.
- weed_chance is the chance per second that weeds appear.
"""

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from random import Random

from game.core.clock import TICK_RATE
from game.core.paths import resource_path

CROPS_FILE = resource_path("data", "crops.json")


class CropState(Enum):
    EMPTY = "empty"
    PLANTED = "planted"        # in the ground, has not started growing
    GROWING = "growing"
    READY = "ready"


@dataclass(frozen=True)
class CropType:
    id: str
    name: str
    stages: int                # number of looks; the last one means ready
    grow_seconds: float
    water_needed: int
    weed_chance: float
    sell_price: int
    seed_cost: int
    unlock_cost: int
    unlock_requires: dict[str, int] | None
    stack: str
    grow_ticks: int = field(init=False)
    water_ticks: int = field(init=False)

    def __post_init__(self):
        if self.stages < 2 or self.grow_seconds <= 0 or self.water_needed < 1:
            raise ValueError(f"crop {self.id!r}: needs 2+ stages, a grow time and 1+ water")
        grow_ticks = round(self.grow_seconds * TICK_RATE)
        object.__setattr__(self, "grow_ticks", grow_ticks)
        # Rounded up, so the last watering always reaches the finish.
        object.__setattr__(self, "water_ticks", -(-grow_ticks // self.water_needed))


def load_crops(path: Path = CROPS_FILE) -> dict[str, CropType]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {crop_id: CropType(id=crop_id, **fields) for crop_id, fields in data.items()}


@dataclass
class Crop:
    type: CropType
    progress: int = 0          # ticks of growth so far
    water: int = 0             # ticks until dry
    weeds: bool = False
    age: int = 0               # ticks since planting

    @property
    def ready(self) -> bool:
        return self.progress >= self.type.grow_ticks

    @property
    def state(self) -> CropState:
        if self.ready:
            return CropState.READY
        return CropState.GROWING if self.progress else CropState.PLANTED

    @property
    def stage(self) -> int:
        """Which look to show: 0 up to stages - 1, the last only when ready."""
        return min(self.progress, self.type.grow_ticks) * (self.type.stages - 1) \
            // self.type.grow_ticks

    @property
    def thirsty(self) -> bool:
        return not self.ready and self.water == 0

    def tick(self, rng: Random) -> None:
        if self.progress >= self.type.grow_ticks:
            return
        self.age += 1
        if self.water:
            self.water -= 1
            if not self.weeds:
                self.progress += 1
        if (self.age % TICK_RATE == 0 and not self.weeds and not self.ready
                and rng.random() < self.type.weed_chance):
            self.weeds = True
