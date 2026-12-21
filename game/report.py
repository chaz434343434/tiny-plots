"""Bug reports and crash logs: plain text files next to the farm. Nothing is ever sent."""

import os
import platform
import time
import traceback
import webbrowser
from dataclasses import asdict
from pathlib import Path

import pygame

from game.core.paths import FROZEN
from game.version import BUG_URL, VERSION

CRASH_FILE, REPORT_FILE = "crash.log", "bug_report.txt"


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


def write_crash(folder: Path, error: BaseException) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / CRASH_FILE
    trace = "".join(traceback.format_exception(error))
    path.write_text(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n{about()}\n{anonymous(trace)}",
                    encoding="utf-8")
    return path


def write_report(folder: Path, sim, settings, window: tuple[int, int], tick_ms: float,
                 draw_ms: float) -> Path:
    crash = folder / CRASH_FILE
    last = crash.read_text(encoding="utf-8", errors="replace") if crash.exists() else "none\n"
    world = sim.world
    text = f"""What went wrong?


What did you do just before?


--- Please keep everything below ---
{about()}
Window {window[0]}x{window[1]}, tick {tick_ms:.2f} ms, draw {draw_ms:.2f} ms
Farm: played {sim.ticks // 1200} minutes, {len(sim.fellas)} fellas, {len(world.plots)} plots, \
{len(world.buildings)} buildings, {sim.economy.gold} gold
Settings: {asdict(settings)}

Last crash: {last}"""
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
