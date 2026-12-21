import json
import os

import pygame
import pytest

from game.app import App
from game.core import save
from game.core.save import BACKUP_EVERY, SaveStore, dump, restore
from game.core.sim import Simulation
from game.render.viewport import INTERNAL_SIZE
from game.render.world_view import load_item_sprites
from game.ui.root import GameUi
from tools import balance_report


@pytest.fixture(scope="module")
def grown():
    """A farm with some of everything, stopped in the middle of the action."""
    sim = balance_report.play(35, echo=lambda text: None).sim
    sim.economy.gold += 500
    for kind in ("bench", "fence", "lantern"):
        for cell in balance_report.free_cells(sim):
            if sim.build(kind, *cell):
                break
    sim.world.drop(sim.fellas[0].cell, _stock({"carrot": 2}))
    sim.fellas[0].move_priority(sim.fellas[0].priority[0], 1)
    sim.fellas[1].toggle(sim.fellas[1].priority[-1])
    for _ in range(777):
        sim.tick()
    return dump(sim)


def _stock(items):
    inventory = save.Inventory()
    for item_id, n in items.items():
        inventory.add(item_id, n)
    return inventory


def small(gold):
    sim = Simulation()
    sim.economy.gold = gold
    return sim


# The data

def test_roundtrip_is_identical(grown):
    assert len(grown["production"]) >= 3
    through_text = json.loads(json.dumps(grown))
    assert through_text == grown                   # nothing JSON would change
    assert dump(restore(through_text)) == grown


@pytest.mark.parametrize("ticks", [1, 13, 401])
def test_a_loaded_farm_plays_on_exactly_the_same(grown, ticks):
    """Save at different moments; both farms must match after a few more minutes."""
    original = restore(grown)
    for _ in range(ticks):
        original.tick()
    copy = restore(json.loads(json.dumps(dump(original))))
    for _ in range(20 * 60 * 4):
        original.tick()
        copy.tick()
    assert dump(copy) == dump(original)


def test_new_farm_roundtrip():
    sim = Simulation()
    assert dump(restore(dump(sim))) == dump(sim)


def test_things_removed_from_the_game_are_skipped(grown):
    data = json.loads(json.dumps(grown))
    data["world"]["buildings"].append(["ufo_99", "ufo", 5, 5])
    data["economy"]["storage"]["moon_rock"] = 4
    data["unlocked"].append("cactus")
    data["world"]["plots"].append([0, 0, "cactus", True])
    data["progress"]["done"].append("fly")
    data["fellas"][0]["type"] = "wizard"
    for fella in data["fellas"]:
        fella["priority"].remove("collect")        # as if saved before that job existed
        fella["enabled"] = [k for k in fella["enabled"] if k != "collect"]
    sim = restore(data)
    for _ in range(400):
        sim.tick()
    assert "moon_rock" not in dict(sim.economy.storage.items())
    assert sim.fellas[0].type.id == "farmhand" and sim.fellas[0].priority[-1].value == "collect"


def test_old_versions_are_migrated(monkeypatch):
    old = dump(small(77))
    old["version"] = 0
    old["economy"]["coins"] = old["economy"].pop("gold")

    def rename(data):
        data["economy"]["gold"] = data["economy"].pop("coins")
        return data
    monkeypatch.setitem(save.MIGRATIONS, 0, rename)
    assert restore(old).economy.gold == 77
    old["version"] = save.VERSION + 1
    with pytest.raises(ValueError, match="newer"):
        restore(old)


# The files

def test_backups_rotate(tmp_path):
    store = SaveStore(tmp_path)
    for i in range(6):
        store.save(small(i), now=1000 + i * (BACKUP_EVERY + 1))
    gold = [json.loads(p.read_text())["game"]["economy"]["gold"]
            for p in (store.path, *store.backups)]
    assert gold == [5, 4, 3, 2]
    store.save(small(99), now=1000 + 5 * (BACKUP_EVERY + 1) + 60)      # too soon for a new one
    assert json.loads(store.backups[0].read_text())["game"]["economy"]["gold"] == 4
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        p.name for p in (store.path, *store.backups))                  # no leftovers


@pytest.mark.parametrize("damage", [
    lambda p: p.unlink(), lambda p: p.write_text(""), lambda p: p.write_bytes(b"\xff\x00" * 50),
    lambda p: p.write_text(p.read_text()[:500]), lambda p: p.write_text("[1, 2]"),
    lambda p: p.write_text('{"saved_at": 1, "game": {"version": 1}}')],
    ids=["missing", "empty", "binary", "cut off", "wrong shape", "incomplete"])
def test_damaged_save_falls_back_to_backup(tmp_path, damage):
    store = SaveStore(tmp_path)
    for i in range(3):
        store.save(small(i), now=1000 + i * (BACKUP_EVERY + 1))
    damage(store.path)
    loaded, note = store.load()
    assert loaded.sim.economy.gold == 1 and "backup" in note
    damage(store.backups[0])
    loaded, note = store.load()
    assert loaded.sim.economy.gold == 0


def test_nothing_readable_starts_fresh_but_keeps_the_files(tmp_path):
    store = SaveStore(tmp_path / "new")
    assert store.load() == (None, "")
    store.save(small(5), now=1000)
    store.path.write_text("garbage")
    loaded, note = store.load()
    assert loaded is None and "unreadable" in note
    kept = list(store.folder.glob("*.unreadable"))
    assert [p.read_text() for p in kept] == ["garbage"]


def test_failed_write_keeps_the_old_save(tmp_path, monkeypatch):
    store = SaveStore(tmp_path)
    store.save(small(1), now=1000)

    def broken(*args):
        raise OSError("disk full")
    monkeypatch.setattr(os, "fsync", broken)
    with pytest.raises(OSError):
        store.save(small(2), now=1001)
    monkeypatch.undo()
    assert store.load()[0].sim.economy.gold == 1


# The app

def test_app_saves_on_quit_and_welcomes_back(tmp_path, monkeypatch):
    store = SaveStore(tmp_path)
    app = App(hidden=True, store=store)
    app.sim.economy.gold = 321
    app.sim.world.set_plot(19, 20, "carrot")
    app.camera.zoom = 3
    app.camera.rotate(5)
    app.run(0.1)
    app.close()

    app = App(hidden=True, store=store)
    assert 315 < app.sim.economy.gold <= 321 and (19, 20) in app.sim.world.plots
    assert (app.camera.zoom, app.camera.turn) == (3, 5) and app.ui.popup is None
    app.close()

    text = json.loads(store.path.read_text())
    text["saved_at"] -= 7200
    store.path.write_text(json.dumps(text))
    app = App(hidden=True, store=store)
    assert app.ui.popup and app.sim.harvested["carrot"] > 20 and not app.ui.hud.toasts
    assert app.ui.click((5, 5)) and app.ui.popup             # covers everything
    app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert app.ui.popup is None

    def broken(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(store, "save", broken)
    app.save_in = 0
    app.run(0.05)                                            # must not crash
    assert "Could not save" in app.ui.hud.toasts[-1][0] and app.saving.problem
    app.close()


def test_app_without_a_store_never_writes(tmp_path, monkeypatch):
    monkeypatch.setattr(save, "write_safely", lambda *a: pytest.fail("wrote to disk"))
    app = App(hidden=True)
    app.save_in = 0
    app.run(0.05)
    assert not app.save()
    app.close()


def test_away_window_fits_the_screen():
    from game.core.offline import Summary
    sim = Simulation()
    ui = GameUi(sim, load_item_sprites(sim.economy.items))
    summary = Summary(9e5, 28800, 123456, save.Counter(dict.fromkeys(sim.economy.items, 99999)),
                      ["Bean", "Clover"], ["a", "b"])
    ui.show_away(summary)
    assert pygame.Rect((0, 0), INTERNAL_SIZE).contains(ui.popup.rect)
    ui.draw(pygame.Surface(INTERNAL_SIZE), (240, 135), None)
    boxes = [r for _, r in ui.popup.hit_boxes()]
    assert len(boxes) == 2 and not boxes[0].colliderect(boxes[1])
    ui.click(boxes[-1].center)
    assert ui.popup is None
