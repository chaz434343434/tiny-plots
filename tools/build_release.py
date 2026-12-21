"""Builds TinyPlots.exe, checks it, and packs the zip to give to players.

Setup once: .venv/Scripts/python -m pip install -r requirements-build.txt
Run:        .venv/Scripts/python tools/build_release.py
Result:     dist/<version>/TinyPlots-<version>-windows.zip
"""

import importlib.metadata
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from game.version import VERSION

DIST = ROOT / "dist" / VERSION          # its own folder, as an older version may be running
EXE = DIST / "TinyPlots.exe"


def build() -> None:
    subprocess.run([sys.executable, "-m", "PyInstaller", "TinyPlots.spec", "--noconfirm",
                    "--distpath", str(DIST),
                    "--log-level", "WARN"], cwd=ROOT, check=True)


def bare_environment(home: Path) -> dict[str, str]:
    """As on a computer without Python: only Windows itself on the PATH."""
    windows = os.environ["SystemRoot"]
    return {"SystemRoot": windows, "PATH": rf"{windows}\System32;{windows}",
            "TEMP": str(home), "TMP": str(home), "USERPROFILE": str(home),
            "SDL_AUDIODRIVER": "dummy"}


def play(folder: Path, seconds: float, *options: str) -> dict:
    """Run the program hidden, from a foreign folder, and return its stats."""
    report = folder / "stats.json"
    report.unlink(missing_ok=True)
    done = subprocess.run([EXE, "--smoke", str(seconds), "--report", report, *options],
                          cwd=folder, env=bare_environment(folder), timeout=90)
    if done.returncode or not report.exists():
        log = folder / "saves" / "crash.log"
        raise SystemExit(f"the packaged game failed ({done.returncode})\n"
                         + (log.read_text(encoding="utf-8") if log.exists() else ""))
    return json.loads(report.read_text(encoding="utf-8"))


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="Tiny Plöts ") as name:
        folder = Path(name)
        saves = ("--save-dir", str(folder / "saves"))
        first = play(folder, 3, *saves)
        again = play(folder, 1, *saves)
        assert first["packaged"] and first["version"] == VERSION, first
        assert first["ticks"] >= 50 and first["songs"] == 2 and first["sounds"] >= 9, first
        assert (folder / "saves" / "farm.json").exists() and again["fellas"] == first["fellas"]
        stress = play(folder, 3, "--stress")
        assert stress["fellas"] == 50, stress
        print(f"checked: {first['fps']} FPS, stress farm {stress['fps']} FPS, "
              f"{first['sounds']} sounds, {first['songs']} songs, saving works")


def licenses() -> str:
    """The libraries inside the program ask for their terms to come along."""
    import pygame
    platformdirs = importlib.metadata.distribution("platformdirs")
    mit = next(f for f in platformdirs.files if f.name == "LICENSE").read_text()
    lgpl = (Path(pygame.__file__).parent / "docs" / "generated" / "LGPL.txt").read_text(
        encoding="utf-8")
    python = (Path(sys.base_prefix) / "LICENSE.txt").read_text(encoding="utf-8")
    parts = (("Tiny Plots is made with these projects",
              f"pygame-ce {pygame.version.ver} (LGPL 2.1), source: "
              "https://github.com/pygame-community/pygame-ce\n"
              "SDL 2, SDL_image, SDL_mixer and SDL_ttf (zlib license), source: "
              "https://github.com/libsdl-org\n"
              f"platformdirs {platformdirs.version} (MIT)\n"
              f"Python {sys.version.split()[0]} (PSF license)\n"
              "PyInstaller (GPL with an exception that allows any program to be packed with it)"),
             ("platformdirs", mit), ("pygame-ce", lgpl), ("Python", python))
    return "\n\n".join(f"{'=' * 70}\n{title}\n{'=' * 70}\n{text}" for title, text in parts)


def pack() -> Path:
    path = DIST / f"TinyPlots-{VERSION}-windows.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as file:
        file.write(EXE, "TinyPlots/TinyPlots.exe")
        file.write(ROOT / "PLAYERS.txt", "TinyPlots/README.txt")
        file.write(ROOT / "CHANGELOG.md", "TinyPlots/CHANGELOG.txt")
        file.writestr("TinyPlots/LICENSES.txt", licenses())
    return path


if __name__ == "__main__":
    build()
    check()
    done = pack()
    print(f"{done} ({done.stat().st_size / 1e6:.1f} MB)")
