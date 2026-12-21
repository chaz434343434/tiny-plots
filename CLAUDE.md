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

- Art: `tools/gen_stacks.py` writes assets/stacks; colors only from game/render/palette.py.
- Benchmark: `.venv\Scripts\python tools/bench_stacks.py` (500 sprites, no window)
- New crop: add it to data/crops.json, optionally a drawing in CROP_ART, then rerun gen_stacks.py.
- Never rotate slices per frame: draw through StackSprite.bake (cached per angle and zoom).
- World units are ground pixels (16 per tile), +y toward the viewer; the camera squashes y by TILT.

## Status
- Phase 1 done (window, scaling, clock, F3 overlay).
- Phase 2 done (stacks, baking, depth-sorted renderer, camera).
- Phase 3 done (Tile/World in game/core, game/render/world_view.py draws ground, fog and hover).
  Skipped: the optional per-tile terrace heights.
- Phase 4 done (data/crops.json, game/core/crop.py, World.plant/water/pull_weeds/harvest/tick).
  Weeds fully stop growth; weed_chance is per second. The click/Q/E/H controls and help text in
  app.py are temporary: Q waters because W pans the camera.
- Next: Phase 5, only when the user asks.
