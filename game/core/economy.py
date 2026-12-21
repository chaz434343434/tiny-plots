"""Items, storage, prices and gold."""

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from game.core.clock import TICK_RATE
from game.core.crop import CropType
from game.core.paths import resource_path

PRODUCTS_FILE = resource_path("data", "products.json")


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    price: int
    stack: str


def load_items(crops: dict[str, CropType], path: Path = PRODUCTS_FILE) -> dict[str, Item]:
    """Products, plus raw crops, which take their name and price from crops.json."""
    items = {}
    for item_id, fields in json.loads(path.read_text(encoding="utf-8")).items():
        if item_id in crops:
            fields = {"name": crops[item_id].name, "price": crops[item_id].sell_price} | fields
        items[item_id] = Item(id=item_id, **fields)
    missing = set(crops) - set(items)
    if missing:
        raise ValueError(f"crops without an entry in products.json: {sorted(missing)}")
    return items


class Inventory:
    """Item counts that can never go negative."""

    def __init__(self):
        self._counts: Counter[str] = Counter()

    def __getitem__(self, item_id: str) -> int:
        return self._counts[item_id]

    def items(self) -> list[tuple[str, int]]:
        return list(self._counts.items())

    @property
    def total(self) -> int:
        return sum(self._counts.values())

    def add(self, item_id: str, n: int = 1) -> None:
        if n < 0:
            raise ValueError("cannot add a negative amount")
        if n:
            self._counts[item_id] += n

    def take(self, item_id: str, n: int = 1) -> int:
        """Remove up to n and return how many were really there."""
        if n < 0:
            raise ValueError("cannot take a negative amount")
        n = min(n, self._counts[item_id])
        self._counts[item_id] -= n
        if not self._counts[item_id]:
            del self._counts[item_id]
        return n

    def move_to(self, other: "Inventory", limit: int | None = None) -> int:
        """Move up to `limit` items (all by default) and return how many moved."""
        left = self.total if limit is None else limit
        moved = 0
        for item_id, n in self.items():
            taken = self.take(item_id, min(n, left - moved))
            other.add(item_id, taken)
            moved += taken
        return moved


class Economy:
    def __init__(self, items: dict[str, Item], gold: int = 0):
        self.items = items
        self.gold = gold
        self.earned = 0                # all gold ever made from selling
        self.spent = 0
        self.refunded = 0
        self.storage = Inventory()
        self.sold: Counter[str] = Counter()
        self.auto_sell = True
        self.bonus = 0                         # percent on top of every price (coziness)
        self._cents = 0
        self.reserved: Counter[str] = Counter()    # kept back for buildings, set by the sim
        # The player's wishes. An item in one of these is never sold.
        self.kept: set[str] = set()
        self.only: dict[str, str] = {}         # item id -> the one building that may use it
        self._timers: dict[str, int] = {}    # stall id -> ticks since its last sale

    def spend(self, amount: int) -> bool:
        if amount > self.gold:
            return False
        self.gold -= amount
        self.spent += amount
        return True

    def sell(self, item_id: str, n: int = 1) -> int:
        """Sell up to n from storage and return the gold made."""
        n = self.storage.take(item_id, n)
        # Hundredths left over from the bonus wait for the next sale, so none get lost.
        gold, self._cents = divmod(
            n * self.items[item_id].price * (100 + self.bonus) + self._cents, 100)
        self.sold[item_id] += n
        self.gold += gold
        self.earned += gold
        return gold

    def is_kept(self, item_id: str) -> bool:
        return item_id in self.kept or item_id in self.only

    def toggle_kept(self, item_id: str) -> None:
        if self.is_kept(item_id):
            self.kept.discard(item_id)
            self.only.pop(item_id, None)
        else:
            self.kept.add(item_id)

    def next_use(self, item_id: str, building_id: str) -> None:
        """Sell extra, then never sell, then only for this building, and around again."""
        if self.only.get(item_id) == building_id:
            del self.only[item_id]
        elif self.is_kept(item_id):
            self.kept.discard(item_id)
            self.only[item_id] = building_id
        else:
            self.kept.add(item_id)

    def for_sale(self) -> dict[str, int]:
        """Stock that may be sold: has a price, no building needs it, and the player lets it go."""
        stock = {item_id: n - self.reserved[item_id] for item_id, n in self.storage.items()
                 if self.items[item_id].price > 0 and not self.is_kept(item_id)}
        return {item_id: n for item_id, n in stock.items() if n > 0}

    def sell_all(self) -> int:
        return sum(self.sell(item_id, n) for item_id, n in self.for_sale().items())

    def tick(self, stalls) -> None:
        """Let every market stall sell a few items when its timer is up."""
        for stall in stalls:
            sells = stall.type.sells
            passed = self._timers.get(stall.id, 0) + 1
            if passed >= sells["seconds"] * TICK_RATE:
                passed = 0
                if self.auto_sell:
                    self._sell_some(sells["items"])
            self._timers[stall.id] = passed

    def _sell_some(self, n: int) -> None:
        """Sell n items one by one, always from the biggest pile."""
        for _ in range(n):
            stock = self.for_sale()
            if not stock:
                return
            self.sell(max(stock, key=stock.get))
