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
- Phase 7 done. Player actions live in Simulation (build, move_building, demolish, buy_land,
  unlock_crop) with a why_not_* twin that returns the reason as text for the UI.
  game/ui: font.py (pixel font), widgets.py (kit), tools.py (what a world click does),
  root.py (GameUi: HUD, toolbar, menus, tooltips), seed_menu, build_menu, fella_menu, shop.
  Seeds cost gold when planted; starter crops are planted even when broke, so no soft-lock.
  data/shop.json has the land price formula and the refund share; data/decorations.json the
  decorations, which are building types with decoration=True.
  Every clickable widget must show up in hit_boxes(): tests/test_ui.py checks for overlaps.
- Phase 8 done. progression.py: counters (COUNTERS) and data/achievements.json; call
  sim.progress.add/set for new ones. Unlocks need gold and unlock_requires harvests.
  Goals menu: game/ui/goals_menu.py. Land reveal: WorldView.update.
  After changing numbers in data/, run tools/balance_report.py. Robot player with 2 fellas
  unlocks wheat, tomato, berry, pumpkin at about minutes 2, 7, 18 and 34.
- Phase 9 done. production.py (Recipe, Production); Simulation.production holds one per building
  with recipes, kept in sync by scan(). Jobs FEED (fetch from storage, then deliver; fella.fetched)
  and COLLECT. Items without a price (fella_part) are never sold and only made up to KEEP_LIMIT;
  economy.reserved keeps ingredients from being sold. aura = sprinkler, beds = cottage.
  data/fella_types.json: hats (HATS in gen_stacks.py), bonuses and craft costs; workshops offer
  all of them (crafts_fellas). Click a production building for game/ui/make_menu.py.
  App warns in a toast when a tick takes over half its time budget (F3 shows tick ms).
- Phase 10 done. Decorations: data/decorations.json (cozy, glow, sway, leaves, seats, connects);
  coziness = percent on all prices (Simulation.coziness, limits in shop.json).
  core/leisure.py + FellaState.STROLL/RELAX: idle fellas sit, chat, wave; work interrupts it.
  Simulation.events feeds render/particles.py. render/daylight.py: DAY_SECONDS, sky tint, lamps,
  sun shear for StackSprite.shadow(). Sway = `lean`, ponds = `wave` with "ripple" slices in the
  stack's json. Camera.rotate (Q/E): Renderer.add turns everything; use near= to sort something in
  front, and angle=-camera.degrees for things that face the viewer. Never add y offsets to sort.
  tools/bench_farm.py times a busy farm with 30 fellas.
- Phase 11 done. core/save.py: dump(sim) / restore(data), SaveStore (atomic writes, backups at
  most every 5 minutes, damaged files renamed to *.unreadable). New state in the simulation must be
  added to dump AND restore; tests/test_save.py plays on after loading and compares everything.
  Changing the format: raise VERSION and add a function to MIGRATIONS.
  core/offline.py catches up in 1-minute steps; new rules that change income belong there too.
  tests/test_offline.py keeps it close to real play; tuning in data/offline.json.
  App only touches the disk when given a store. Saves: %LOCALAPPDATA%\TinyPlots, or --save-dir.
  Tests and check scripts must never use the default folder: that is the player's real farm.
- Phase 12 done. game/settings.py: Settings in settings.json next to the saves, never in farm.json.
  game/audio.py: buses sfx and music under master; play(name) finds assets/audio/name.ogg or
  name_0..n.ogg. tools/gen_audio.py makes all sounds and songs (needs ffmpeg; songs.json has the
  exact loop lengths). Simulation.events are heard through Particles(listen=...).
  ui/screens.py (title, pause, settings, new farm), ui/guide.py (from the JSON, key G),
  core/hints.py + data/hints.json (5 cards, step saved in extra["hint"]; Hints.restart
  counts from extra["hint_base"]).
  GameUi.popups is a stack; a popup with pauses=True stops the ticks. Time on the title screen
  counts as away: App.away_since, caught up in App.play. New farm moves saves to old_farms/.
  Menus may be smaller than the world (ui_layout): use ui_mouse() for the UI, mouse_pos() for the
  world, and GameUi.size instead of INTERNAL_SIZE inside game/ui.
  Not done: key remapping (optional in the plan).
- Phase 13 done. `main.py --stress`: 50 fellas, 1000 plots (game/stress.py), never saved; add
  --smoke 4 --uncapped for numbers. render/scene.py keeps the ground with shadows as one picture
  and crops, tufts and buildings as ready images; it looks for changes every poll_seconds.
  A new look for tiles or buildings must be noticed in Scene._poll or _rebuild (rebuilds follow
  World.walk_version, turn, zoom and sun). Moving things still go through Renderer.add.
  TaskBoard.scan repeats the rules of is_valid for plots: change both.
  tests/test_performance.py compares every shortcut with the slow way.
- Phase 14 done: first release 1.0.0. `tools/build_release.py` builds dist/<version>/TinyPlots.exe from
  TinyPlots.spec, runs it with a bare PATH, and packs the zip for players (PLAYERS.txt becomes its
  README). Needs requirements-build.txt. Find files only with core/paths.resource_path.
  A release: raise game/version.py, add to CHANGELOG.md, run tools/soak.py and the build.
  BUG_URL in game/version.py is empty: "Report a bug" then only writes bug_report.txt.
  Crashes go to <user folder>\CC Games\logs\Tiny Plots.log (%CC_LIBRARY%\logs if set);
  game/cc_crash.py is a copy of CCGameLauncher/kit/cc_crash.py: change it there. --smoke runs write
  crash.log into their --save-dir instead. Tests get their own CC_LIBRARY (tests/conftest.py).
  tools/gen_icon.py makes the icon.
- 1.1.0: game/desktop.py, the farm as part of the desktop (settings.desktop, on by default; App
  self.overlay). The window is borderless and the color cutout.CLEAR is see-through, so anything
  half transparent or multiplied over empty pixels must go between Cutout.take and restore.
  WorldView.island draws only owned land with an earth edge, plus land for sale while buying.
  App.frame_farm picks zoom and place; nothing smaller than desktop.MIN_ZOOM.
  Hidden runs use a normal window; App(hidden=True, on_desktop=True) tests the overlay.
  render/crate.py fills crates with the real storage.
- 1.2.0: render/critters.py, animals that are pure functions of time ("visitors" in the building
  data; lanterns always draw moths). Fireflies are drawn after the night tint, the rest before.
  WorldView.feet (set by App.draw) bends grass under fellas. "smoke" = chimney position.
- 1.3.0: ui/movable.py, every UI piece can be dragged (settings.layout, shares of the free room).
  New pieces must be listed in GameUi._pieces. App.press asks ui.grab first; the click of a
  button that was not dragged comes with ui.drop. GameUi.click still clicks at once.
  Building.turns = clockwise quarter turns. Use Building.size and Building.spot, not type.size,
  for anything that stands on the map; StackSprite.turned gives the picture. Saved in
  world["turned"], apart from the building list, so older versions can still open the farm.
- 1.4.0: on GitHub (public): chaz434343434/tiny-plots. game/updates.py lets the packaged game replace
  itself with the newest release. To give everyone a new version: raise game/version.py, add to
  CHANGELOG.md, commit, run `tools/publish.py` (tests, build, release). Every copy updates to it,
  so never publish anything untested. Release files must keep their names: TinyPlots.exe and
  latest.json. The swap happens after the game closed; `--update` does it before starting.
- 1.5.0: Economy.kept / Economy.only and Production.first are the player's wishes for goods;
  TaskBoard.usable is the one place that says what a building may take from storage.
  World.sprinkled = tiles kept wet, planted or not. Popups keep their place too ("window <class>").
  The exe carries CCGame = "tiny-plots" in its version info for the user's CC Game Launcher.
  ui/launcher_note.py: the optional CC Game Launcher note (same rules as the launcher's kit/cc_promo.py).
  tests/conftest.py points APPDATA at a temporary folder for every test.
- 1.5.2: on the desktop the window covers the whole work area of its screen; the farm is drawn in
  App.box. App.world_frame / ui_frame map the window to the farm and to the menus. GameUi.home is
  the farm's box in menu pixels: usual places are inside it, layout shares are of it and may lie
  outside (settings.FAR). desktop.HEADROOM = room above the farm for bubbles (tests/test_headroom.py).
- All phases of PLAN.md are done. Left: its stretch goals, itch.io upload, key remapping.
