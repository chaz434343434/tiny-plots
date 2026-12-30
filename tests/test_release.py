"""Version, crash log, bug report and everything the packaged program needs."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pygame
import pytest

import main
from game import report
from game.app import App
from game.core.paths import resource_path
from game.core.save import SaveStore
from game.core.sim import Simulation
from game.settings import Settings
from game.version import BUG_URL, VERSION

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_in_the_changelog():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)
    newest = re.search(r"^## (\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    assert newest[1] == VERSION
    assert BUG_URL == "" or BUG_URL.startswith("https://")


def test_files_are_only_found_through_resource_path():
    """Anything else may work from source and fail in the packaged program."""
    for path in (ROOT / "game").rglob("*.py"):
        if path.name != "paths.py":
            assert "__file__" not in path.read_text(encoding="utf-8"), path
    assert resource_path("data", "crops.json").exists()
    assert resource_path("assets", "ui", "icon.png").exists()


def test_packaged_program_looks_in_its_own_folder(tmp_path):
    code = ("import sys; sys.frozen = True; sys._MEIPASS = sys.argv[1]\n"
            "from game.core.paths import resource_path; print(resource_path('data', 'a.json'))")
    done = subprocess.run([sys.executable, "-c", code, str(tmp_path)], cwd=ROOT,
                          capture_output=True, text=True, check=True)
    assert Path(done.stdout.strip()) == tmp_path / "data" / "a.json"


def crash(*_):
    raise RuntimeError(f"no such file: {Path.home() / 'secret.txt'}")


def test_crash_of_a_build_check_stays_with_its_saves(tmp_path, monkeypatch):
    monkeypatch.setattr(App, "run", crash)
    with pytest.raises(SystemExit) as end:
        main.main(["--smoke", "1", "--save-dir", str(tmp_path)])
    assert end.value.code == 1
    log = (tmp_path / "crash.log").read_text(encoding="utf-8")
    assert "RuntimeError: no such file" in log and VERSION in log
    assert str(Path.home()) not in log and Path.home().name not in log
    assert not (tmp_path / "farm.json").exists()           # a broken state is never saved
    assert not shared_log().exists()


def shared_log() -> Path:
    return Path(os.environ["CC_LIBRARY"]) / "logs" / "Tiny Plots.log"


@pytest.mark.parametrize("where", ["game", "thread", "inside SDL"])
def test_crash_goes_to_the_log_folder_of_all_cc_games(tmp_path, where):
    """The whole program, started like a player does."""
    code = """if True:
        import faulthandler, runpy, sys, threading
        from pathlib import Path
        from game.app import App
        where = sys.argv.pop(1)
        def crash():
            raise RuntimeError(f"forced crash {Path.home() / 'secret.txt'}")
        def start(*args, **kwargs):
            if where == "thread":
                threading.Thread(target=crash).start()
                sys.exit()
            if where == "inside SDL":
                faulthandler._sigsegv()
            crash()
        App.__init__ = start
        runpy.run_path("main.py", run_name="__main__")
        """
    subprocess.run([sys.executable, "-c", code, where, "--save-dir", str(tmp_path)], cwd=ROOT,
                   env=os.environ | {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"},
                   capture_output=True, timeout=60)
    log = shared_log().read_text(encoding="utf-8")
    if where == "inside SDL":
        assert "Windows fatal exception" in log or "Segmentation fault" in log
    else:
        assert re.search(rf"^=== \S+ \S+  Tiny Plots {VERSION} ===$", log, re.M)
        assert "RuntimeError: forced crash ~" in log and log.count("===\n") == 1
        assert str(Path.home()) not in log
    assert not (tmp_path / "crash.log").exists()
    assert report.last_crash(tmp_path) != "none\n"
    assert str(Path.home()) not in report.last_crash(tmp_path)


def test_account_name_of_a_crash_inside_sdl_is_cleaned_at_the_next_start(tmp_path):
    log = shared_log()
    log.parent.mkdir(parents=True)
    path = str(Path.home() / "game.py")
    log.write_text(f'=== a crash ===\n  File "{path}", line 1\n  File "{path.upper()}", line 2\n')
    assert Path.home().name.lower() not in report.last_crash(tmp_path).lower()   # not even before
    subprocess.run([sys.executable, "-c", "from game.report import watch_crashes; watch_crashes()"],
                   cwd=ROOT, env=os.environ, check=True, timeout=60)
    text = log.read_text(encoding="utf-8")
    assert "=== a crash ===" in text and text.count("~") == 2
    assert Path.home().name.lower() not in text.lower()


def test_player_is_told_about_a_crash(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(main, "run", crash)
    monkeypatch.setattr(pygame.display, "message_box", lambda *a: shown.append(a))
    monkeypatch.delenv("SDL_VIDEODRIVER", raising=False)
    with pytest.raises(SystemExit):
        main.main(["--save-dir", str(tmp_path)])
    assert len(shown) == 1 and str(shared_log()) in shown[0][1]
    blocked = tmp_path / "file"
    blocked.write_text("in the way")
    monkeypatch.setenv("CC_LIBRARY", str(blocked))
    with pytest.raises(SystemExit):
        main.main(["--save-dir", str(tmp_path)])           # not even the log can be written
    assert len(shown) == 2 and "could not be written" in shown[1][1]


def test_bug_report(tmp_path):
    assert report.last_crash(tmp_path) == "none\n"
    (tmp_path / "crash.log").write_text("RuntimeError: from an older version")
    assert "older version" in report.last_crash(tmp_path)
    for text in ("the first one", "oh no"):
        assert report.log_crash(RuntimeError(text)) == shared_log()
    path = report.write_report(tmp_path, Simulation(), Settings(), (1280, 720), 0.1, 2)
    text = path.read_text(encoding="utf-8")
    for part in (VERSION, "What went wrong?", "1280x720", "2 fellas", "oh no", "'autosave': 60"):
        assert part in text
    assert "the first one" not in text and "older version" not in text     # only the last crash
    assert str(Path.home()) not in text


def test_bug_button(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr("game.app.open_report", opened.append)
    app = App(hidden=True, store=SaveStore(tmp_path))
    app.ui.open("Game")
    button = next(w for w, _ in app.ui.menus["Game"].hit_boxes()
                  if getattr(w, "text", "") == "Report a bug")
    app.ui.click(button.rect.center)
    assert opened == [tmp_path / "bug_report.txt"] and opened[0].exists()
    monkeypatch.setattr("game.app.write_report", lambda *a: (_ for _ in ()).throw(OSError("full")))
    app.ui.click(button.rect.center)
    assert len(opened) == 1 and app.ui.hud.toasts
    app.close()


def test_smoke_report(tmp_path):
    file = tmp_path / "stats.json"
    main.main(["--smoke", "0.3", "--report", str(file)])
    stats = json.loads(file.read_text())
    assert stats["version"] == VERSION and stats["frames"] > 0 and not stats["packaged"]


def test_player_readme_and_licenses():
    text = (ROOT / "PLAYERS.txt").read_text(encoding="utf-8")
    assert "Report a bug" in text and "TinyPlots.exe" in text
    sys.path.insert(0, str(ROOT / "tools"))
    import build_release
    licenses = build_release.licenses()
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in licenses.upper() and "platformdirs" in licenses
