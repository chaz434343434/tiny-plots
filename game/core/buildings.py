"""Building data and placed buildings."""

import json
from dataclasses import dataclass
from pathlib import Path

BUILDINGS_FILE = Path(__file__).resolve().parents[2] / "data" / "buildings.json"


@dataclass(frozen=True)
class BuildingType:
    id: str
    name: str
    size: tuple[int, int]
    cost: int
    stack: str
    stores: bool = False           # fellas deliver items here
    sells: dict | None = None      # {"items": n, "seconds": s}: auto-sells n items every s
    recipes: tuple = ()            # Phase 9
    aura: dict | None = None       # Phase 9


def load_buildings(path: Path = BUILDINGS_FILE) -> dict[str, BuildingType]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {building_id: BuildingType(**(fields | {"id": building_id,
                                                   "size": tuple(fields["size"])}))
            for building_id, fields in data.items()}


@dataclass(frozen=True)
class Building:
    id: str                        # unique, also stored as Tile.occupant
    type: BuildingType
    x: int                         # top-left tile
    y: int

    @property
    def cells(self) -> list[tuple[int, int]]:
        w, h = self.type.size
        return [(self.x + dx, self.y + dy) for dy in range(h) for dx in range(w)]
