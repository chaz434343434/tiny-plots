"""Turns a whole Simulation into plain JSON data and back, and keeps the files safe.

A loaded farm continues exactly like the saved one would have, down to the dice.
"""

import json
import os
import shutil
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from platformdirs import user_data_dir

from game.core.buildings import Building
from game.core.crop import Crop
from game.core.economy import Inventory
from game.core.fella import Fella, FellaState
from game.core.sim import Simulation
from game.core.tasks import JOBS, Task, TaskType
from game.core.world import World

VERSION = 1
# from version -> function that turns that data into the next version
MIGRATIONS: dict[int, Callable[[dict], dict]] = {}

BACKUPS = 3
BACKUP_EVERY = 5 * 60      # seconds between backups, so three of them reach back a while


# Data

def _stock(inventory: Inventory) -> dict[str, int]:
    return {item_id: n for item_id, n in inventory.items() if n}


def _fill(inventory: Inventory, data: dict[str, int], known) -> None:
    for item_id, n in data.items():
        if item_id in known:
            inventory.add(item_id, n)


def _task(task: Task | None) -> list | None:
    return task and [task.type.value, task.x, task.y, task.deliver]


def _read_task(data: list | None) -> Task | None:
    return data and Task(TaskType(data[0]), *data[1:])


def _rng(rng) -> list:
    kind, numbers, extra = rng.getstate()
    return [kind, list(numbers), extra]


def _set_rng(rng, data: list) -> None:
    rng.setstate((data[0], tuple(data[1]), data[2]))


def dump(sim: Simulation) -> dict:
    """Everything about a game that is not in the data files."""
    world, economy, board = sim.world, sim.economy, sim.board
    return {
        "version": VERSION,
        "ticks": sim.ticks,
        "world": {
            "size": [world.width, world.height], "seed": world.seed, "rng": _rng(world.rng),
            "owned": ["".join(".#"[world.get(x, y).owned] for x in range(world.width))
                      for y in range(world.height)],
            "plots": [[x, y, t.planned, t.replant] for (x, y), t in world.plots.items()],
            "crops": [[x, y, t.crop.type.id, t.crop.progress, t.crop.water, t.crop.weeds,
                       t.crop.age] for (x, y), t in world.planted.items()],
            "buildings": [[b.id, b.type.id, b.x, b.y] for b in world.buildings.values()],
            # Not part of the list above, so older versions of the game can still read it.
            "turned": {b.id: b.turns for b in world.buildings.values() if b.turns},
            "next_building": world._next_building,
            "piles": [[x, y, _stock(pile)] for (x, y), pile in world.piles.items()],
            "walk_version": world.walk_version},
        "economy": {
            "gold": economy.gold, "earned": economy.earned, "spent": economy.spent,
            "refunded": economy.refunded, "storage": _stock(economy.storage),
            "sold": dict(economy.sold), "auto_sell": economy.auto_sell, "bonus": economy.bonus,
            "cents": economy._cents, "reserved": dict(economy.reserved),
            "kept": sorted(economy.kept), "only": dict(economy.only),
            "timers": dict(economy._timers)},
        "unlocked": sorted(sim.unlocked),
        "harvested": dict(sim.harvested),
        "progress": {"counters": dict(sim.progress.counters), "done": list(sim.progress.done)},
        "production": {building_id: {
            "active": p.recipe and p.recipe.key, "running": p.running and p.running.key,
            "ticks_left": p.ticks_left, "enough": p.enough, "first": p.first,
            "inputs": _stock(p.inputs), "output": _stock(p.output),
            "stored": _stock(p.stored)}
            for building_id, p in sim.production.items()},
        "fellas": [_dump_fella(f) for f in sim.fellas],
        "leisure_rng": _rng(sim.leisure.rng),
        "board": {"tasks": [_task(t) for t in board.tasks],
                  "claims": [[_task(t), fella_id] for t, fella_id in board.claims.values()]}}


def _dump_fella(f: Fella) -> dict:
    return {
        "name": f.name, "type": f.type.id,
        "priority": [kind.value for kind in f.priority],
        "enabled": [kind.value for kind in f.priority if kind in f.enabled],
        "xp": {kind.value: n for kind, n in f.xp.items()},
        "carrying": _stock(f.carrying), "cell": list(f.cell),
        "at": [f.x, f.y, f.last_x, f.last_y], "walked": f.walked, "facing": f.facing,
        "state": f.state.value, "task": _task(f.task), "path": [list(cell) for cell in f.path],
        "path_version": f.path_version, "fetched": f.fetched, "work_left": f.work_left,
        "rest": f.rest, "unreachable": sorted(_task(t) for t in f.unreachable),
        "unreachable_version": f.unreachable_version, "bored": f.bored,
        "leisure": f.leisure, "leisure_left": f.leisure_left,
        "seat": f.seat and [f.seat[0], f.seat[1], list(f.seat[2])]}


def migrate(data: dict) -> dict:
    version = data["version"]
    if version > VERSION:
        raise ValueError(f"made by a newer version of the game ({version})")
    while version < VERSION:
        data = MIGRATIONS[version](data)
        version += 1
        data["version"] = version
    return data


def restore(data: dict) -> Simulation:
    """The opposite of dump. Things that no longer exist in the data files are left out."""
    data = migrate(data)
    w = data["world"]
    world = World(*w["size"], start_size=0, seed=w["seed"])
    sim = Simulation(world, starter_buildings=False)       # starters are replaced below
    items, crops = sim.economy.items, world.crops

    for tile, mark in zip(world.tiles, "".join(w["owned"]), strict=True):
        tile.owned = mark == "#"
    for x, y, planned, replant in w["plots"]:
        if planned in crops:
            world.set_plot(x, y, planned, replant)
    for x, y, crop_id, *numbers in w["crops"]:
        if crop_id in crops and (x, y) in world.plots:
            tile = world.get(x, y)
            tile.crop = Crop(crops[crop_id], *numbers)
            world.planted[x, y] = tile
    for building_id, type_id, x, y in w["buildings"]:
        if type_id in world.building_types:
            building = Building(building_id, world.building_types[type_id], x, y,
                                int(w.get("turned", {}).get(building_id, 0)) % 4)
            world.buildings[building_id] = building
            for cell in building.cells:
                world.set_occupant(*cell, building_id)
    world._next_building = w["next_building"]
    for x, y, stock in w["piles"]:
        pile = Inventory()
        _fill(pile, stock, items)
        if pile.total:
            world.piles[x, y] = pile
    world.walk_version = w["walk_version"]
    _set_rng(world.rng, w["rng"])

    e, economy = data["economy"], sim.economy
    economy.gold, economy.earned, economy.spent = e["gold"], e["earned"], e["spent"]
    economy.refunded, economy.auto_sell, economy.bonus = e["refunded"], e["auto_sell"], e["bonus"]
    economy._cents, economy._timers = e["cents"], dict(e["timers"])
    economy.sold, economy.reserved = Counter(e["sold"]), Counter(e["reserved"])
    _fill(economy.storage, e["storage"], items)
    economy.kept.update(i for i in e.get("kept", ()) if i in items)
    economy.only.update((i, b) for i, b in e.get("only", {}).items() if i in items)

    sim.ticks = data["ticks"]
    sim.unlocked |= set(data["unlocked"]) & set(crops)
    sim.harvested = Counter(data["harvested"])
    sim.progress.counters = Counter(data["progress"]["counters"])
    sim.progress.done = [i for i in data["progress"]["done"] if i in sim.progress.achievements]

    sim._sync_production()
    saved = data["production"]
    for building_id, production in sim.production.items():
        if building_id not in saved:
            continue
        p, recipes = saved[building_id], {r.key: r for r in production.recipes}
        active = recipes.get(p["active"])
        production.active = production.recipes.index(active) if active else None
        production.running = recipes.get(p["running"])
        production.ticks_left, production.enough = p["ticks_left"], p["enough"]
        production.first = bool(p.get("first", False))
        _fill(production.inputs, p["inputs"], items)
        _fill(production.output, p["output"], items)
        _fill(production.stored, p.get("stored", {}), items)

    sim.fellas.clear()
    for f in data["fellas"]:
        _restore_fella(sim, f)
    _set_rng(sim.leisure.rng, data["leisure_rng"])
    sim.board.tasks = {_read_task(t): None for t in data["board"]["tasks"]}
    claims = [(_read_task(t), fella_id) for t, fella_id in data["board"]["claims"]]
    sim.board.claims = {task.cell: (task, fella_id) for task, fella_id in claims}
    sim._update_land_price()
    sim.events.clear()
    return sim


def _restore_fella(sim: Simulation, data: dict) -> None:
    priority = [TaskType(kind) for kind in data["priority"]]
    new_jobs = [kind for kind in JOBS if kind not in priority]     # added by a game update
    type_id = data["type"] if data["type"] in sim.fella_types else "farmhand"
    f = sim.add_fella(data["name"], tuple(data["cell"]), (*priority, *new_jobs), type_id)
    f.enabled = {TaskType(kind) for kind in data["enabled"]} | set(new_jobs)
    f.xp = Counter({TaskType(kind): n for kind, n in data["xp"].items()})
    _fill(f.carrying, data["carrying"], sim.economy.items)
    f.x, f.y, f.last_x, f.last_y = data["at"]
    f.state, f.task = FellaState(data["state"]), _read_task(data["task"])
    f.path = [tuple(cell) for cell in data["path"]]
    f.unreachable = {_read_task(t) for t in data["unreachable"]}
    seat = data["seat"]
    f.seat = seat and (seat[0], seat[1], tuple(seat[2]))
    for name in ("walked", "facing", "path_version", "fetched", "work_left", "rest",
                 "unreachable_version", "bored", "leisure", "leisure_left"):
        setattr(f, name, data[name])


# Files

def default_folder() -> Path:
    return Path(user_data_dir("TinyPlots", appauthor=False))


def write_safely(path: Path, text: str) -> None:
    """Write next to the target, then swap, so a crash never leaves half a file."""
    temp = path.with_name(path.name + ".tmp")
    with open(temp, "w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    for attempt in range(5):
        try:
            os.replace(temp, path)
            return
        except PermissionError:                # a virus scanner may hold it for a moment
            if attempt == 4:
                raise
            time.sleep(0.02)


@dataclass
class Loaded:
    sim: Simulation
    saved_at: float                # seconds since 1970
    extra: dict = field(default_factory=dict)
    note: str = ""                 # what the player should know, if anything went wrong


class SaveStore:
    """One farm on disk: farm.json plus a few older backups."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.path = self.folder / "farm.json"
        self.backups = [self.folder / f"farm.backup{i}.json" for i in range(1, BACKUPS + 1)]

    def set_aside(self) -> Path | None:
        """Move the farm and its backups out of the way, keeping them. Raises OSError with
        everything back in place when that fails."""
        files = [path for path in (self.path, *self.backups) if path.exists()]
        if not files:
            return None
        stamp, n = time.strftime("%Y-%m-%d_%H-%M-%S"), 1
        folder = self.folder / "old_farms" / stamp
        while folder.exists():
            n += 1
            folder = folder.with_name(f"{stamp}_{n}")
        folder.mkdir(parents=True)
        moved = []
        try:
            for path in files:
                os.rename(path, folder / path.name)
                moved.append(path)
        except OSError:
            for path in moved:
                os.rename(folder / path.name, path)
            folder.rmdir()
            raise
        return folder

    def save(self, sim: Simulation, extra: dict | None = None, now: float | None = None) -> None:
        """Raises OSError when the disk does not cooperate; older files stay intact."""
        now = time.time() if now is None else now
        data = {"saved_at": now, "extra": extra or {}, "game": dump(sim)}
        text = json.dumps(data, separators=(",", ":"))
        self.folder.mkdir(parents=True, exist_ok=True)
        self._back_up(now)
        write_safely(self.path, text)

    def _back_up(self, now: float) -> None:
        """Keep the previous save as the newest backup, if the last one is old enough."""
        newest = self.backups[0]
        if not self.path.exists() or (
                newest.exists() and 0 <= now - newest.stat().st_mtime < BACKUP_EVERY):
            return
        for older, newer in zip(reversed(self.backups), reversed(self.backups[:-1])):
            if newer.exists():
                os.replace(newer, older)
        temp = newest.with_name(newest.name + ".tmp")
        shutil.copyfile(self.path, temp)
        os.replace(temp, newest)
        os.utime(newest, (now, now))

    def load(self) -> tuple[Loaded | None, str]:
        """The newest readable save, or None. Damaged files are set aside, never deleted.
        The text says what went wrong, or is empty."""
        damaged = 0
        for path in (self.path, *self.backups):
            try:
                text = path.read_text(encoding="utf-8")
            except FileNotFoundError:
                continue
            except (OSError, UnicodeDecodeError):
                damaged += self._set_aside(path)
                continue
            try:
                data = json.loads(text)
                loaded = Loaded(restore(data["game"]), float(data["saved_at"]),
                                dict(data.get("extra", {})))
            except Exception:                  # whatever is wrong with it, try the next one
                damaged += self._set_aside(path)
                continue
            if path is not self.path:
                loaded.note = "Your save was missing or damaged.\nLoaded a backup instead."
            return loaded, loaded.note
        if damaged:
            return None, "Your saves could not be read.\nThey were kept as .unreadable files."
        return None, ""

    @staticmethod
    def _set_aside(path: Path) -> int:
        """Rename it, so autosaves do not push it over the good backups."""
        for i in range(100):
            target = path.with_name(f"{path.name}.{i}.unreadable")
            if not target.exists():
                try:
                    os.replace(path, target)
                except OSError:
                    pass
                break
        return 1
