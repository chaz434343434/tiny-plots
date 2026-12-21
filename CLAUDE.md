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
  Weeds fully stop growth; weed_chance is per second.
- Phase 5 done. game/core/sim.py (Simulation) owns the world, TaskBoard, Pathfinder and fellas;
  fella.py is the state machine, pathfind.py the A*, data/fellas.json the speeds and starters.
  A plot is a tile with `planned` set (World.set_plot / clear_plot); fellas plant and replant it.
  Change buildings only through World.set_occupant, so cached paths update.
- Phase 6 done. economy.py (Inventory, Economy, items), buildings.py (types in data/buildings.json),
  data/start.json (starting gold and buildings). Raw crops take name and price from crops.json.
  Harvest -> fella.carrying -> storage via Task(CARRY, deliver=True), or a pile in World.piles when
  it cannot be delivered. Place buildings with World.add_building / remove_building.
  game/ui/hud.py shows gold, stock and the sell buttons, and gets clicks before the world.
  seed_cost and building cost are not charged yet (Phase 7 shop / seed picker).
  Left/right click plot marking and the help text in app.py are temporary until the Phase 7 UI.
- Next: Phase 7, only when the user asks.
