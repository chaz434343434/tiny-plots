"""The grid of tiles and the rules about what fits where."""

from random import Random

from game.core.crop import Crop, CropType, load_crops
from game.core.tile import Tile

WORLD_SIZE = (40, 40)
START_SIZE = 6


class World:
    def __init__(self, width: int = WORLD_SIZE[0], height: int = WORLD_SIZE[1],
                 start_size: int = START_SIZE, seed: int = 1,
                 crops: dict[str, CropType] | None = None):
        if width <= 0 or height <= 0:
            raise ValueError("world size must be positive")
        self.width, self.height, self.seed = width, height, seed
        self.rng = Random(seed)
        self.crops = load_crops() if crops is None else crops
        self.planted: dict[tuple[int, int], Tile] = {}    # tiles with a crop
        self.plots: dict[tuple[int, int], Tile] = {}      # tiles with a planned crop
        self.walk_version = 0                             # goes up when paths may change
        self.tiles = [Tile(x, y) for y in range(height) for x in range(width)]
        left, top = (width - start_size) // 2, (height - start_size) // 2
        for tile in self.tiles:
            tile.owned = (left <= tile.x < left + start_size
                          and top <= tile.y < top + start_size)

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def get(self, x: int, y: int) -> Tile | None:
        """The tile at (x, y), or None outside the world."""
        return self.tiles[y * self.width + x] if self.in_bounds(x, y) else None

    def neighbors(self, x: int, y: int) -> list[Tile]:
        """The up to four tiles that share an edge with (x, y)."""
        around = (self.get(x, y - 1), self.get(x + 1, y), self.get(x, y + 1), self.get(x - 1, y))
        return [tile for tile in around if tile is not None]

    def is_walkable(self, x: int, y: int) -> bool:
        """Fellas stay on owned land and walk around buildings, but may cross crops."""
        tile = self.get(x, y)
        return tile is not None and tile.owned and tile.occupant is None

    def can_place(self, x: int, y: int, width: int = 1, height: int = 1) -> bool:
        """Whether something this big fits with its top-left corner at (x, y)."""
        for ty in range(y, y + height):
            for tx in range(x, x + width):
                tile = self.get(tx, ty)
                if (tile is None or not tile.owned or tile.occupant is not None
                        or tile.crop is not None):
                    return False
        return True

    def tick(self) -> None:
        """Advance the world by one logic step."""
        for tile in self.planted.values():
            tile.crop.tick(self.rng)

    def set_occupant(self, x: int, y: int, occupant: str | None) -> None:
        """Put a building on a tile or clear it. Always use this, so paths update."""
        if occupant is not None:
            self.clear_plot(x, y)
        self.get(x, y).occupant = occupant
        self.walk_version += 1

    def set_plot(self, x: int, y: int, crop_id: str) -> bool:
        """Choose what grows here. A crop already growing is finished first."""
        if crop_id not in self.crops:
            raise KeyError(crop_id)
        if not self.is_walkable(x, y):         # owned, and nothing built on it
            return False
        tile = self.get(x, y)
        tile.planned, tile.ground_type = crop_id, "soil"
        self.plots[x, y] = tile
        return True

    def clear_plot(self, x: int, y: int) -> bool:
        """Turn a plot back into grass, losing whatever grew there."""
        tile = self.plots.pop((x, y), None)
        if tile is None:
            return False
        self.planted.pop((x, y), None)
        tile.crop = tile.planned = None
        tile.ground_type = "grass"
        return True

    # Farm work. Each returns something truthy if it changed the tile.

    def plant(self, x: int, y: int, crop_id: str) -> bool:
        crop_type = self.crops[crop_id]
        if not self.can_place(x, y):
            return False
        self.set_plot(x, y, crop_id)
        tile = self.get(x, y)
        tile.crop = Crop(crop_type)
        self.planted[x, y] = tile
        return True

    def water(self, x: int, y: int) -> bool:
        """Fill the tile up. Extra water is not stored."""
        tile = self.planted.get((x, y))
        if tile is None or tile.crop.ready or tile.crop.water == tile.crop.type.water_ticks:
            return False
        tile.crop.water = tile.crop.type.water_ticks
        return True

    def pull_weeds(self, x: int, y: int) -> bool:
        tile = self.planted.get((x, y))
        if tile is None or not tile.crop.weeds:
            return False
        tile.crop.weeds = False
        return True

    def harvest(self, x: int, y: int, force: bool = False) -> str | None:
        """Take a ready crop and return its id. `force` takes unripe ones too."""
        tile = self.planted.get((x, y))
        if tile is None or not (tile.crop.ready or force):
            return None
        crop_id = tile.crop.type.id
        tile.crop = None
        del self.planted[x, y]
        return crop_id
