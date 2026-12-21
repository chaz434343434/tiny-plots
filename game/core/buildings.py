"""Building data and placed buildings."""

import json
from dataclasses import dataclass, replace
from pathlib import Path

from game.core.paths import resource_path

DATA = resource_path("data")
BUILDINGS_FILE = DATA / "buildings.json"
DECORATIONS_FILE = DATA / "decorations.json"


@dataclass(frozen=True)
class BuildingType:
    id: str
    name: str
    size: tuple[int, int]
    cost: int
    stack: str
    stores: bool = False           # fellas deliver items here
    sells: dict | None = None      # {"items": n, "seconds": s}: auto-sells n items every s
    recipes: tuple[dict, ...] = ()     # raw recipes, see production.py
    crafts_fellas: bool = False    # also offers every type in fella_types.json
    aura: dict | None = None       # {"kind": "water", "radius": r}
    beds: int = 0                  # raises the fella limit
    text: str = ""                 # one line for the menus
    decoration: bool = False
    cozy: int = 0                  # percent added to all prices, see Simulation.coziness
    seats: int = 0                 # resting fellas sit here
    # Only for looks:
    glow: float = 0                # radius of its light at night, in tiles
    sway: int = 0                  # how far the top moves in the wind, in pixels
    leaves: bool = False           # drops leaves
    visitors: str = ""             # small animals it draws, see render/critters.py
    smoke: tuple | None = None     # (x, y, height) of its chimney, in pixels from its corner
    connects: bool = False         # joins its neighbors: the stack exists as <stack>_0 to _15

    def turned_size(self, turns: int) -> tuple[int, int]:
        return self.size[::-1] if turns % 2 else self.size


def load_buildings(path: Path = BUILDINGS_FILE) -> dict[str, BuildingType]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {building_id: BuildingType(**(fields | {"id": building_id,
                                                   "size": tuple(fields["size"]),
                                                   "recipes": tuple(fields.get("recipes", ()))}))
            for building_id, fields in data.items()}


def load_all_building_types() -> dict[str, BuildingType]:
    """Buildings and decorations together: both are placed the same way."""
    decorations = {k: replace(v, decoration=True)
                   for k, v in load_buildings(DECORATIONS_FILE).items()}
    return load_buildings() | decorations


@dataclass(frozen=True)
class Building:
    id: str                        # unique, also stored as Tile.occupant
    type: BuildingType
    x: int                         # top-left tile
    y: int
    turns: int = 0                 # quarter turns, clockwise

    @property
    def size(self) -> tuple[int, int]:
        """Width and height the way it stands. The type only knows the size before turning."""
        return self.type.turned_size(self.turns)

    def spot(self, x: float, y: float) -> tuple[float, float]:
        """Where a point of the unturned building is on the map, all in tiles."""
        w, h = self.type.size
        for _ in range(self.turns % 4):
            x, y, w, h = h - y, x, h, w
        return self.x + x, self.y + y

    @property
    def cells(self) -> list[tuple[int, int]]:
        w, h = self.size
        return [(self.x + dx, self.y + dy) for dy in range(h) for dx in range(w)]

    def around(self, radius: int) -> list[tuple[int, int]]:
        """All tiles up to `radius` away, diagonals included, itself too."""
        w, h = self.size
        return [(x, y) for y in range(self.y - radius, self.y + h + radius)
                for x in range(self.x - radius, self.x + w + radius)]
