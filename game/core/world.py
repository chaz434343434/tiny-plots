"""The grid of tiles and the rules about what fits where."""

from dataclasses import replace
from random import Random

from game.core.buildings import Building, BuildingType, load_all_building_types
from game.core.crop import Crop, CropType, load_crops
from game.core.economy import Inventory
from game.core.tile import Tile

WORLD_SIZE = (40, 40)
START_SIZE = 6


class World:
    def __init__(self, width: int = WORLD_SIZE[0], height: int = WORLD_SIZE[1],
                 start_size: int = START_SIZE, seed: int = 1,
                 crops: dict[str, CropType] | None = None,
                 building_types: dict[str, BuildingType] | None = None):
        if width <= 0 or height <= 0:
            raise ValueError("world size must be positive")
        self.width, self.height, self.seed = width, height, seed
        self.rng = Random(seed)
        self.crops = load_crops() if crops is None else crops
        self.building_types = (load_all_building_types() if building_types is None
                               else building_types)
        self.buildings: dict[str, Building] = {}
        self._next_building = 1
        self.piles: dict[tuple[int, int], Inventory] = {}    # items lying on the ground
        self.planted: dict[tuple[int, int], Tile] = {}    # tiles with a crop
        self.plots: dict[tuple[int, int], Tile] = {}      # tiles with a planned crop
        self._sprinkled: tuple[int, set] = (-1, set())    # for this walk_version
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

    def can_place(self, x: int, y: int, width: int = 1, height: int = 1,
                  ignore: str | None = None) -> bool:
        """Whether a building this big fits with its top-left corner at (x, y).

        `ignore` is the id of a building that is about to move out of the way.
        """
        for ty in range(y, y + height):
            for tx in range(x, x + width):
                tile = self.get(tx, ty)
                if (tile is None or not tile.owned or tile.occupant not in (None, ignore)
                        or tile.crop is not None or tile.planned is not None or (tx, ty) in self.piles):
                    return False
        return True

    def tick(self) -> None:
        """Advance the world by one logic step."""
        rng = self.rng
        for tile in self.planted.values():
            crop = tile.crop
            if crop.progress < crop.type.grow_ticks:       # ripe ones just stand there
                crop.tick(rng)

    def set_occupant(self, x: int, y: int, occupant: str | None) -> None:
        """Put a building on a tile or clear it. Always use this, so paths update."""
        if occupant is not None:
            self.clear_plot(x, y)
        self.get(x, y).occupant = occupant
        self.walk_version += 1

    def add_building(self, type_id: str, x: int, y: int, turns: int = 0) -> Building | None:
        kind = self.building_types[type_id]
        if not self.can_place(x, y, *kind.turned_size(turns)):
            return None
        building = Building(f"{type_id}_{self._next_building}", kind, x, y, turns % 4)
        self._next_building += 1
        self.buildings[building.id] = building
        for cell in building.cells:
            self.set_occupant(*cell, building.id)
        return building

    def remove_building(self, building_id: str) -> None:
        for cell in self.buildings.pop(building_id).cells:
            self.set_occupant(*cell, None)

    def move_building(self, building_id: str, x: int, y: int, turns: int | None = None) -> bool:
        """`turns` is how it faces afterwards, by default as before."""
        old = self.buildings[building_id]
        turns = old.turns if turns is None else turns % 4
        if not self.can_place(x, y, *old.type.turned_size(turns), ignore=building_id):
            return False
        for cell in old.cells:
            self.set_occupant(*cell, None)
        self.buildings[building_id] = moved = replace(old, x=x, y=y, turns=turns)
        for cell in moved.cells:
            self.set_occupant(*cell, building_id)
        return True

    @property
    def owned_count(self) -> int:
        return sum(tile.owned for tile in self.tiles)

    def touches_owned(self, x: int, y: int) -> bool:
        return any(tile.owned for tile in self.neighbors(x, y))

    def own(self, x: int, y: int) -> None:
        self.get(x, y).owned = True
        self.walk_version += 1

    def building_at(self, x: int, y: int) -> Building | None:
        tile = self.get(x, y)
        return self.buildings.get(tile.occupant) if tile else None

    @property
    def sprinkled(self) -> set[tuple[int, int]]:
        """Every tile that a sprinkler keeps wet, planted or not."""
        if self._sprinkled[0] != self.walk_version:
            self._sprinkled = self.walk_version, {
                cell for b in self.buildings.values() if b.type.aura
                and b.type.aura["kind"] == "water" for cell in b.around(b.type.aura["radius"])}
        return self._sprinkled[1]

    def storages(self) -> list[Building]:
        return [b for b in self.buildings.values() if b.type.stores]

    def access_cells(self, building: Building) -> list[tuple[int, int]]:
        """Walkable tiles next to a building, where a fella can stand to use it."""
        around = {(t.x, t.y): None for cell in building.cells for t in self.neighbors(*cell)}
        return [cell for cell in around if self.is_walkable(*cell)]

    # Items on the ground

    def drop(self, cell: tuple[int, int], items: Inventory) -> None:
        if items.total:
            items.move_to(self.piles.setdefault(cell, Inventory()))

    def pick_up(self, cell: tuple[int, int], into: Inventory, limit: int) -> int:
        pile = self.piles.get(cell)
        if pile is None:
            return 0
        moved = pile.move_to(into, limit)
        if not pile.total:
            del self.piles[cell]
        return moved

    def set_plot(self, x: int, y: int, crop_id: str, replant: bool = True) -> bool:
        """Choose what grows here. A crop already growing is finished first."""
        if crop_id not in self.crops:
            raise KeyError(crop_id)
        if not self.is_walkable(x, y):         # owned, and nothing built on it
            return False
        tile = self.get(x, y)
        tile.planned, tile.replant, tile.ground_type = crop_id, replant, "soil"
        self.plots[x, y] = tile
        return True

    def clear_plot(self, x: int, y: int) -> bool:
        """Turn a plot back into grass, losing whatever grew there."""
        tile = self.plots.pop((x, y), None)
        if tile is None:
            return False
        self.planted.pop((x, y), None)
        tile.crop = tile.planned = None
        tile.replant = True
        tile.ground_type = "grass"
        return True

    # Farm work. Each returns something truthy if it changed the tile.

    def can_plant(self, x: int, y: int) -> bool:
        return self.is_walkable(x, y) and self.get(x, y).crop is None

    def plant(self, x: int, y: int, crop_id: str) -> bool:
        crop_type = self.crops[crop_id]
        if not self.can_plant(x, y):
            return False
        tile = self.get(x, y)
        self.set_plot(x, y, crop_id, tile.replant)
        tile.crop = Crop(crop_type)
        if (x, y) in self.sprinkled:           # the soil was wet already
            tile.crop.water = crop_type.water_ticks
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
        if not tile.replant:
            self.clear_plot(x, y)
        return crop_id
