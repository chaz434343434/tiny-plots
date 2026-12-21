"""One square of land."""

from dataclasses import dataclass


@dataclass
class Tile:
    x: int
    y: int
    owned: bool = False
    ground_type: str = "grass"
    occupant: str | None = None    # id of the building or decoration standing here
    crop: object | None = None     # filled in by Phase 4
    weeds: bool = False
    wet: bool = False
