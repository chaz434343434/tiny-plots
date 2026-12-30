"""Bug reports (next to the farm) and crash logs: plain text files. Nothing is ever sent.

Crashes go to the log folder all CC games share, see cc_crash.py. Only the check of a new build
(--smoke) writes its crash next to its own saves.
"""

import os
import platform
import time
import traceback
import webbrowser
from dataclasses import asdict
from pathlib import Path

import pygame

from game import cc_crash
from game.core.paths import FROZEN
from game.version import BUG_URL, VERSION

NAME = "Tiny Plots"
CRASH_FILE, REPORT_FILE = "crash.log", "bug_report.txt"
LONGEST = 20_000            # characters of a crash in a bug report


def anonymous(text: str) -> str:
    """Paths in error messages contain the name of the Windows account."""
    home = str(Path.home())
    for form in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
        text = text.replace(form, "~")
    return text


def about() -> str:
    sdl = ".".join(map(str, pygame.get_sdl_version()))
    return (f"Tiny Plots {VERSION} ({'packaged' if FROZEN else 'from source'})\n"
            f"{platform.platform()}, Python {platform.python_version()}, "
            f"pygame-ce {pygame.version.ver}, SDL {sdl}\n")


def watch_crashes() -> None:
    """Also write down errors in threads and crashes inside SDL. Call once, first thing."""
    cc_crash.install(NAME, VERSION)


def log_crash(error: BaseException) -> Path | None:
    """Add it to the shared log. None when that did not work or is turned off."""
    cc_crash._game[:] = NAME, VERSION
    path = Path(cc_crash.path())
    before = path.stat().st_size if path.is_file() else 0
    sdl = ".".join(map(str, pygame.get_sdl_version()))
    cc_crash.note(error, f"pygame-ce {pygame.version.ver}, SDL {sdl}, "
                         f"{'packaged' if FROZEN else 'from source'}")
    return path if path.is_file() and path.stat().st_size > before else None


def last_crash(folder: Path) -> str:
    """The newest crash in the shared log, or else the one versions before 1.5.3 left."""
    cc_crash._game[:] = NAME, VERSION
    for path in (Path(cc_crash.path()), folder / CRASH_FILE):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        start = max(0, text.rfind("\n=== ") + 1)      # what follows may be a crash inside SDL
        if text.strip():
            return anonymous(text[start:][-LONGEST:].strip()) + "\n"
    return "none\n"


def write_crash(folder: Path, error: BaseException) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / CRASH_FILE
    trace = "".join(traceback.format_exception(error))
    path.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n{about()}\n{anonymous(trace)}",
                    encoding="utf-8")
    return path


def write_report(folder: Path, sim, settings, window: tuple[int, int], tick_ms: float,
                 draw_ms: float) -> Path:
    world = sim.world
    text = f"""What went wrong?


What did you do just before?


--- Please keep everything below ---
{about()}
Window {window[0]}x{window[1]}, tick {tick_ms:.2f} ms, draw {draw_ms:.2f} ms
Farm: played {sim.ticks // 1200} minutes, {len(sim.fellas)} fellas, {len(world.plots)} plots, \
{len(world.buildings)} buildings, {sim.economy.gold} gold
Settings: {asdict(settings)}

Last crash: {last_crash(folder)}"""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / REPORT_FILE
    path.write_text(text, encoding="utf-8")
    return path


def open_report(path: Path) -> None:
    """Show the file in the text editor, and the bug page if there is one."""
    if hasattr(os, "startfile"):
        os.startfile(path)
    if BUG_URL:
        webbrowser.open(BUG_URL)
