# Tiny Plots
Python 3.11+ + pygame-ce idle farming game with sprite-stacked art. Full plan: PLAN.md.
- Setup: `py -3.12 -m venv .venv` then `.venv\Scripts\python -m pip install -r requirements.txt`
- Run: `.venv\Scripts\python main.py`   Test: `.venv\Scripts\python -m pytest -q`
- Windowless check: `.venv\Scripts\python main.py --smoke 3` (hidden window, prints FPS and tick counts)
- game/core must never import pygame display/draw code (headless-testable).
- All content lives in data/*.json. Add content by editing JSON, not code.
- Internal render resolution is 480x270, scaled up with nearest-neighbor.
- Logic runs on a fixed 20 ticks/second timestep, independent of FPS.
- One phase at a time. Keep the game runnable at the end of every phase.

## Status
- Phase 1 done (window, scaling, clock, F3 overlay). Next: Phase 2, only when the user asks.
