import argparse
from pathlib import Path

from game.app import MAX_FPS, App
from game.core.save import SaveStore, default_folder
from game.settings import SettingsFile


def main() -> None:
    parser = argparse.ArgumentParser(description="Tiny Plots")
    parser.add_argument("--uncapped", action="store_true", help="render as fast as possible")
    parser.add_argument("--smoke", type=float, metavar="SECONDS",
                        help="run with a hidden window for SECONDS, print stats, exit; "
                             "never loads or saves unless --save-dir is given")
    parser.add_argument("--save-dir", type=Path, metavar="FOLDER",
                        help=f"where farm and settings are saved (default: {str(default_folder()).replace('%', '%%')})")
    args = parser.parse_args()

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


if __name__ == "__main__":
    main()
