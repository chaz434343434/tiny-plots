"""One square of land."""

from dataclasses import dataclass

from game.core.crop import Crop, CropState


@dataclass
class Tile:
    x: int
    y: int
    owned: bool = False
    ground_type: str = "grass"     # "grass", or "soil" once something was planted
    occupant: str | None = None    # id of the building or decoration standing here
    crop: Crop | None = None
    planned: str | None = None     # crop id to (re)plant here; set means this is a plot
    replant: bool = True           # False: back to grass after one harvest

    @property
    def crop_state(self) -> CropState:
        return self.crop.state if self.crop else CropState.EMPTY

    @property
    def weeds(self) -> bool:
        return self.crop is not None and self.crop.weeds

    @property
    def wet(self) -> bool:
        return self.crop is not None and self.crop.water > 0
