import argparse

from game.app import MAX_FPS, App


def main() -> None:
    parser = argparse.ArgumentParser(description="Tiny Plots")
    parser.add_argument("--uncapped", action="store_true", help="render as fast as possible")
    parser.add_argument("--smoke", type=float, metavar="SECONDS",
                        help="run with a hidden window for SECONDS, print stats, exit")
    args = parser.parse_args()

    app = App(max_fps=0 if args.uncapped else MAX_FPS, hidden=args.smoke is not None)
    try:
        app.run(args.smoke)
    finally:
        app.close()
    if args.smoke is not None:
        print(f"{args.smoke:g}s: {app.frames} frames, {app.clock.total_ticks} logic ticks, "
              f"last second {app.fps.rate:.1f} FPS / {app.tps.rate:.1f} ticks")


if __name__ == "__main__":
    main()
