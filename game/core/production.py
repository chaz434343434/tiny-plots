"""Buildings that turn items into other items, or into a new fella."""

from collections import Counter
from dataclasses import dataclass, field

from game.core.clock import TICK_RATE
from game.core.economy import Inventory

OUTPUT_LIMIT = 6               # a building pauses when this many finished items wait
KEEP_LIMIT = 6                 # items without a price (parts) are only made up to this stock


@dataclass(frozen=True)
class Recipe:
    inputs: dict[str, int]
    outputs: dict[str, int]
    seconds: float
    fella: str | None = None   # fella type to craft instead of items; made once, not repeated

    @classmethod
    def from_json(cls, data: dict) -> "Recipe":
        if not data["out"] or data["seconds"] <= 0:
            raise ValueError(f"recipe needs an output and a time: {data}")
        return cls(dict(data["in"]), dict(data["out"]), data["seconds"])

    @property
    def key(self) -> str:
        """Names the recipe in save files."""
        return self.fella or next(iter(self.outputs))

    @property
    def ticks(self) -> int:
        return round(self.seconds * TICK_RATE)


@dataclass
class Production:
    """What is going on inside one placed building."""

    recipes: list[Recipe]
    active: int | None = None              # index of the chosen recipe, None when paused
    inputs: Inventory = field(default_factory=Inventory)
    output: Inventory = field(default_factory=Inventory)
    # Made here and kept here, like parts in a workshop: never carried to a crate.
    keeps: frozenset[str] = frozenset()
    stored: Inventory = field(default_factory=Inventory)
    running: Recipe | None = None
    ticks_left: int = 0
    first: bool = False                    # the player wants its ingredients brought first
    enough: bool = False                   # stock is full: no new batch, no more deliveries

    @property
    def recipe(self) -> Recipe | None:
        return None if self.active is None else self.recipes[self.active]

    def choose(self, index: int | None) -> None:
        """Switch recipes. Loaded items that are no longer needed can be collected again."""
        self.active = index
        needed = self.recipe.inputs if self.recipe else {}
        for item_id, n in self.inputs.items():
            extra = n - needed.get(item_id, 0)
            if extra > 0:
                self.output.add(item_id, self.inputs.take(item_id, extra))

    def empty_out(self) -> Inventory:
        """Everything inside, including the ingredients of an unfinished batch."""
        contents = Inventory()
        self.inputs.move_to(contents)
        self.output.move_to(contents)
        self.stored.move_to(contents)
        if self.running:
            for item_id, n in self.running.inputs.items():
                contents.add(item_id, n)
            self.running = None
        return contents

    def missing(self) -> dict[str, int]:
        """What must still be brought before the next batch can start."""
        if self.recipe is None or self.enough:
            return {}
        return {item_id: n - self.have(item_id) for item_id, n in self.recipe.inputs.items()
                if n > self.have(item_id)}

    def have(self, item_id: str) -> int:
        return self.inputs[item_id] + self.stored[item_id]

    def load(self, carried: Inventory) -> int:
        """Take what is missing out of someone's hands."""
        moved = 0
        for item_id, n in self.missing().items():
            taken = carried.take(item_id, n)
            self.inputs.add(item_id, taken)
            moved += taken
        return moved

    @property
    def share_done(self) -> float:
        return 1 - self.ticks_left / self.running.ticks if self.running else 0.0

    def tick(self) -> Recipe | None:
        """Advance one step. Returns the recipe on the tick it is finished."""
        finished = None
        if self.running:
            self.ticks_left -= 1
            if self.ticks_left <= 0:
                finished, self.running = self.running, None
                for item_id, n in finished.outputs.items():
                    (self.stored if item_id in self.keeps else self.output).add(item_id, n)
        if (not self.running and self.recipe and not self.enough and not self.missing()
                and self.output.total < OUTPUT_LIMIT):
            self.running = self.recipe
            self.ticks_left = self.running.ticks
            for item_id, n in self.running.inputs.items():
                self.stored.take(item_id, n - self.inputs.take(item_id, n))
            if self.running.fella:         # one is enough; go back to the first recipe
                self.active = None if self.recipes[0].fella else 0
        return finished


def reserved_items(productions) -> Counter[str]:
    """Stock that selling must leave alone: what buildings still miss for their next batch.
    Anything more is sold; the player can keep more with Economy.kept."""
    keep: Counter[str] = Counter()
    for production in productions:
        keep.update(production.missing())
    return keep
