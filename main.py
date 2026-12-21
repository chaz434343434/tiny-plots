import argparse
from pathlib import Path

from game.app import MAX_FPS, App
from game.core.save import SaveStore, default_folder
from game.settings import SettingsFile
from game.stress import stress_farm


def main() -> None:
    parser = argparse.ArgumentParser(description="Tiny Plots")
    parser.add_argument("--uncapped", action="store_true", help="render as fast as possible")
    parser.add_argument("--smoke", type=float, metavar="SECONDS",
                        help="run with a hidden window for SECONDS, print stats, exit; "
                             "never loads or saves unless --save-dir is given")
    parser.add_argument("--save-dir", type=Path, metavar="FOLDER",
                        help=f"where farm and settings are saved (default: {str(default_folder()).replace('%', '%%')})")
    parser.add_argument("--stress", action="store_true",
                        help="a huge farm (50 fellas, 1000 plots) with speed info; not saved")
    args = parser.parse_args()

    if args.stress:
        run_stress(args)
        return
    folder = args.save_dir or (default_folder() if args.smoke is None else None)
    app = App(max_fps=0 if args.uncapped else MAX_FPS, hidden=args.smoke is not None,
              store=SaveStore(folder) if folder else None,
              settings_file=SettingsFile(folder) if folder else None, title=args.smoke is None)
    try:
        app.run(args.smoke)
    finally:
        app.close()
    if args.smoke is not None:
        print(f"{args.smoke:g}s: {app.frames} frames, {app.clock.total_ticks} logic ticks, "
              f"last second {app.fps.rate:.1f} FPS / {app.tps.rate:.1f} ticks")


def run_stress(args) -> None:
    app = App(max_fps=0 if args.uncapped else MAX_FPS, hidden=args.smoke is not None,
              sim=stress_farm())
    app.show_debug, app.settings.hints = True, False
    app.camera.zoom = 1                        # the most to draw
    try:
        app.run(args.smoke)
    finally:
        app.close()
    sim = app.sim
    print(f"{len(sim.fellas)} fellas, {len(sim.world.plots)} plots, "
          f"{len(sim.world.buildings)} buildings: {app.fps.rate:.0f} FPS, "
          f"{app.tps.rate:.1f} ticks a second, tick {app.tick_ms:.2f} ms, draw {app.draw_ms:.2f} ms")


if __name__ == "__main__":
    main()
