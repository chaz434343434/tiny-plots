import argparse
import json
import os
import sys
import traceback
from pathlib import Path

import pygame

from game.app import MAX_FPS, App
from game.core.paths import FROZEN
from game.core.save import SaveStore, default_folder
from game.report import write_crash
from game.settings import SettingsFile
from game.stress import stress_farm
from game.version import VERSION


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Tiny Plots {VERSION}")
    parser.add_argument("--uncapped", action="store_true", help="render as fast as possible")
    parser.add_argument("--smoke", type=float, metavar="SECONDS",
                        help="run with a hidden window for SECONDS, print stats, exit; "
                             "never loads or saves unless --save-dir is given")
    parser.add_argument("--save-dir", type=Path, metavar="FOLDER",
                        help="where farm and settings are saved "
                             f"(default: {str(default_folder()).replace('%', '%%')})")
    parser.add_argument("--stress", action="store_true",
                        help="a huge farm (50 fellas, 1000 plots) with speed info; not saved")
    parser.add_argument("--report", type=Path, metavar="FILE",
                        help="with --smoke: also write the stats here, for checking a build")
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> None:
    hidden = args.smoke is not None
    max_fps = 0 if args.uncapped else MAX_FPS
    if args.stress:
        app = App(max_fps=max_fps, hidden=hidden, sim=stress_farm(), on_desktop=False)
        app.show_debug, app.settings.hints = True, False
        app.camera.zoom = 1                    # the most to draw
    else:
        folder = args.save_dir or (None if hidden else default_folder())
        app = App(max_fps=max_fps, hidden=hidden, store=SaveStore(folder) if folder else None,
                  settings_file=SettingsFile(folder) if folder else None, title=not hidden)
    try:
        app.run(args.smoke)
        stats = {"version": VERSION, "packaged": FROZEN, "frames": app.frames,
                 "ticks": app.clock.total_ticks, "fps": round(app.fps.rate, 1),
                 "ticks_per_second": round(app.tps.rate, 1), "tick_ms": round(app.tick_ms, 2),
                 "draw_ms": round(app.draw_ms, 2), "fellas": len(app.sim.fellas),
                 "plots": len(app.sim.world.plots), "gold": app.sim.economy.gold,
                 "sounds": len(app.audio.effects), "songs": len(app.audio.songs)}
    finally:
        app.close()
    if hidden or args.stress:
        print(f"{stats['frames']} frames, {stats['ticks']} logic ticks, last second "
              f"{stats['fps']} FPS / {stats['ticks_per_second']} ticks, tick {stats['tick_ms']} ms, "
              f"draw {stats['draw_ms']} ms, {stats['fellas']} fellas, {stats['plots']} plots")
    if args.report:
        args.report.write_text(json.dumps(stats, indent=2), encoding="utf-8")


def main(argv: list[str] | None = None) -> None:
    args = parse(argv)
    try:
        run(args)
    except Exception as error:                 # a windowed program has no console to show this
        traceback.print_exc()
        folder = args.save_dir or (default_folder() if args.smoke is None else None)
        place = "It could not be written to a file."
        if folder:
            try:
                place = f"Details are in:\n{write_crash(folder, error)}"
            except OSError:
                pass
        if args.smoke is None and os.environ.get("SDL_VIDEODRIVER") != "dummy":
            pygame.display.message_box("Tiny Plots has crashed", "Sorry! Your farm is safe up to "
                                       f"the last autosave.\n\n{place}", "error")
        sys.exit(1)


if __name__ == "__main__":
    main()
