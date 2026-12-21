"""The game replacing itself with a newer version. Uses a small server on this computer."""

import json
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import main
from game import updates
from game.app import App
from game.updates import FAILED, NEWEST, READY, Updater, numbers

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import publish

NEW = b"MZ the new program" * 9000


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@pytest.fixture
def web(tmp_path):
    """(address, folder) of pretend releases with version 2.0.0."""
    folder = tmp_path / "web"
    exe = folder / "download" / "v2.0.0" / "TinyPlots.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(NEW)
    info = folder / "latest" / "download" / "latest.json"
    info.parent.mkdir(parents=True)
    info.write_text(json.dumps(publish.latest(exe, "2.0.0")))
    server = ThreadingHTTPServer(("127.0.0.1", 0),
                                 lambda *a: Quiet(*a, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", folder
    server.shutdown()
    server.server_close()


@pytest.fixture
def updater(tmp_path, web):
    exe = tmp_path / "My Games" / "Farm.exe"           # players may rename it
    exe.parent.mkdir()
    exe.write_bytes(b"MZ the old program")
    return Updater(exe, web[0], "1.9.0")


def change(web, **values):
    path = web[1] / "latest" / "download" / "latest.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | values))


def test_updates_itself(updater):
    updater.check()
    assert updater.wait(10) and updater.found == "2.0.0" and updater.text == "Restart to update"
    assert updater.exe.read_bytes() == b"MZ the old program"          # not while it runs
    assert updater.install()
    assert updater.exe.read_bytes() == NEW and not updater.new.exists()
    assert updater.old.read_bytes() == b"MZ the old program"
    again = Updater(updater.exe, updater.base, "2.0.0")
    assert again.just_updated
    again.check()
    assert not again.wait(10) and again.state == NEWEST and not again.old.exists()
    assert not again.install()


def test_versions_are_numbers():
    assert numbers("1.10.0") > numbers("1.9.3") > numbers("1.9.0")
    for odd in ("", "1.2", "1.2.3-beta", "1.2.3/../4", "x"):
        with pytest.raises(ValueError):
            numbers(odd)


@pytest.mark.parametrize("version", ["1.9.0", "1.8.7"])
def test_never_goes_back(updater, web, version):
    change(web, version=version)
    updater.check()
    assert not updater.wait(10) and updater.state == NEWEST and not updater.new.exists()


@pytest.mark.parametrize("odd", [{"sha256": "0" * 64}, {"size": 17}, {"size": len(NEW) + 1},
                                 {"size": 10**12}, {"size": "9"}, {"version": "../../evil"}])
def test_damaged_downloads_are_thrown_away(updater, web, odd):
    change(web, **odd)
    updater.check()
    assert not updater.wait(10) and updater.state == FAILED and updater.problem
    assert not updater.new.exists() and not updater.install()
    assert updater.exe.read_bytes() == b"MZ the old program"


def test_no_internet_is_no_problem(updater):
    updater.base = "http://127.0.0.1:9"
    updater.poll(automatic=False)
    assert updater.thread is None              # switched off in the settings
    updater.poll(automatic=True)
    assert not updater.wait(30) and updater.state == FAILED and updater.can_press
    thread = updater.thread
    updater.poll(automatic=True)
    assert updater.thread is thread            # and it does not try again and again


def test_failed_swap_leaves_the_old_program(updater):
    updater.check()
    assert updater.wait(10)
    updater.new.unlink()                       # as if a virus scanner took it
    assert not updater.install()
    assert updater.exe.read_bytes() == b"MZ the old program" and updater.state == FAILED


def test_in_the_game(updater):
    app = App(hidden=True, updater=updater)
    app.run(0.1)
    assert updater.wait(10)
    app.running = True
    app.run(0.1)
    assert any("2.0.0" in str(toast[0]) for toast in app.ui.hud.toasts)
    app.ui.open("Game")
    button = next(w for w, _ in app.ui.menus["Game"].hit_boxes()
                  if callable(getattr(w, "text", "")) and w.text() == "Restart to update")
    app.running = True
    app.ui.click(button.rect.center)
    assert app.restart and not app.running
    app.close()


def test_setting_switches_it_off(updater):
    app = App(hidden=True, updater=updater)
    app.settings.auto_update = False
    app.run(0.1)
    assert updater.thread is None
    app.close()


def test_start_with_update(updater, monkeypatch):
    started = []
    monkeypatch.setattr(main, "packaged_updater", lambda: updater)
    monkeypatch.setattr(Updater, "launch", lambda self, arguments: started.append(arguments))
    main.main(["--update", "--smoke", "0.1"])
    assert started == [["--smoke", "0.1"]] and updater.exe.read_bytes() == NEW


def test_installs_when_the_player_quits(updater, monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(main, "packaged_updater", lambda: updater)
    monkeypatch.setattr(Updater, "launch", lambda self, arguments: started.append(arguments))
    monkeypatch.setattr(App, "run", lambda self, seconds: (updater.check(), updater.wait(10)))
    options = ["--save-dir", str(tmp_path / "saves"), "--stress"]     # no window or real farm
    monkeypatch.setattr(main, "App", lambda **k: App(**k | {"hidden": True}))
    with pytest.raises(AttributeError):        # `run` above leaves no numbers to print
        main.run(main.parse(options), updater)
    assert updater.state == READY
    main.finish(updater, False, options)
    assert updater.exe.read_bytes() == NEW and not started


def test_a_crashing_version_still_gets_updates(updater, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "packaged_updater", lambda: updater)
    monkeypatch.setattr(main, "run", lambda *a: 1 / 0)
    monkeypatch.setattr("pygame.display.message_box", lambda *a: None)
    with pytest.raises(SystemExit):
        main.main(["--save-dir", str(tmp_path / "saves")])
    assert updater.exe.read_bytes() == NEW


def test_from_source_there_is_no_updater():
    assert updates.packaged_updater() is None


def test_release_notes():
    assert "- " in publish.notes() and "## " not in publish.notes()



def test_restart_to_update_saves_the_farm_first(updater, monkeypatch, tmp_path):
    """The farm and settings are on disk before the new version starts."""
    saves, seen, real_run = tmp_path / "saves", [], App.run

    def play_then_restart(app, seconds):
        app.play()                             # leave the title screen
        real_run(app, 0.2)
        app.sim.economy.gold = 4242            # changed after the last autosave
        app.settings.music = 0.35
        updater.check()
        assert updater.wait(10)
        app.restart_updated()                  # what the button does
        app.running = True
        real_run(app, 0.05)
        app.fps.rate = app.tps.rate = 0.0

    def launch(self, arguments):
        farm = json.loads((saves / "farm.json").read_text(encoding="utf-8"))
        settings = json.loads((saves / "settings.json").read_text(encoding="utf-8"))
        seen.append((farm["game"]["economy"]["gold"], settings["music"],
                     self.exe.read_bytes() == NEW))

    monkeypatch.setattr(main, "App", lambda **k: App(**k | {"hidden": True}))
    monkeypatch.setattr(App, "run", play_then_restart)
    monkeypatch.setattr(Updater, "launch", launch)
    options = ["--save-dir", str(saves)]
    restart = main.run(main.parse(options), updater)
    assert restart and not seen                # nothing started while the game was open
    main.finish(updater, restart, options)
    assert seen == [(4242, 0.35, True)]
