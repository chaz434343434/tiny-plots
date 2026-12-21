# Tiny Plots: Build Plan for Claude Code

A cozy idle farming game in Python. Tiny workers ("fellas") water, weed, harvest, carry and craft on a grid terrace. The player assigns tasks, sells crops, buys land and decorations, and crafts more fellas. **Art style: sprite stacking** (3D-looking objects built from stacked 2D slices) in a cozy low-res pixel look.

> Game title: **Tiny Plots**, an original game inspired by cozy idle farming games. It uses its own name, art and content.

---

## 0. How to use this document with Claude Code

1. Create an empty folder, run `claude` inside it, and put this file in the folder as `PLAN.md`.
2. Tell Claude Code: *"Read PLAN.md. Do Phase 1 only. Stop when its acceptance checks pass and tell me how to run it."*
3. Run the game after every phase. Only move on when the phase works.
4. Commit after each phase (`git init` first, then `git commit -am "phase N"`).
5. Keep `CLAUDE.md` (see Section 2) up to date so Claude Code remembers the rules between sessions.

**Golden rules for Claude Code:**
- Do one phase at a time. Don't build ahead.
- Game data (crops, recipes, prices) goes in JSON files, never hardcoded in logic.
- Game logic must not import pygame rendering code. Logic and rendering stay separate, so logic can be tested headless.
- Every phase ends with a runnable game and a short test.

---

## 1. Tech stack

| Part | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | Your requirement |
| Engine | `pygame-ce` | Maintained fork of pygame, fast surfaces, easy pixel scaling |
| Images | `Pillow` | Generates stack slices procedurally and builds sprite sheets |
| Data | JSON files | Easy to edit and mod |
| Saves | JSON in a user folder | Simple, debuggable |
| Tests | `pytest` | Logic tests without a window |
| Packaging (late) | `PyInstaller` | Turn it into an .exe |

Setup:
```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install pygame-ce pillow pytest
```

---

## 2. Project layout and CLAUDE.md

```
tiny_plots/
├─ CLAUDE.md
├─ PLAN.md
├─ requirements.txt
├─ main.py                  # entry point
├─ tools/
│  ├─ gen_stacks.py         # procedural stack generator (Pillow)
│  └─ pack_sheets.py        # packs slices into sheets
├─ assets/
│  ├─ stacks/               # generated: <name>/<name>_00.png ... _NN.png
│  ├─ ui/
│  └─ audio/
├─ data/
│  ├─ crops.json
│  ├─ products.json
│  ├─ buildings.json
│  ├─ decorations.json
│  ├─ fella_types.json
│  └─ achievements.json
├─ game/
│  ├─ core/                 # NO pygame rendering imports here
│  │  ├─ world.py           # grid, tiles, ownership
│  │  ├─ tile.py
│  │  ├─ crop.py            # growth state machine
│  │  ├─ fella.py           # worker AI
│  │  ├─ tasks.py           # task queue and assignment
│  │  ├─ economy.py         # gold, selling, prices
│  │  ├─ production.py      # buildings and recipes
│  │  ├─ progression.py     # unlocks, achievements
│  │  ├─ clock.py           # fixed timestep and offline catch-up
│  │  └─ save.py
│  ├─ render/
│  │  ├─ stack.py           # StackSprite and the stack renderer
│  │  ├─ camera.py
│  │  ├─ renderer.py        # world draw, depth sort
│  │  ├─ effects.py         # wobble, particles
│  │  └─ atlas.py
│  ├─ ui/
│  │  ├─ widgets.py
│  │  ├─ hud.py
│  │  ├─ fella_menu.py
│  │  ├─ build_menu.py
│  │  └─ shop.py
│  └─ app.py                # game loop, state wiring
└─ tests/
```

**Contents for `CLAUDE.md`:**
```md
# Tiny Plots
Python 3.11 + pygame-ce idle farming game with sprite-stacked art.
- Run: `python main.py`   Test: `pytest -q`
- game/core must never import pygame display/draw code (headless-testable).
- All content lives in data/*.json. Add content by editing JSON, not code.
- Internal render resolution is 480x270, scaled up with nearest-neighbor.
- Logic runs on a fixed 20 ticks/second timestep, independent of FPS.
- One phase at a time. Keep the game runnable at the end of every phase.
```

---

## 3. Sprite stacking: how the art works

A stacked sprite is a 3D-looking object built from **N flat horizontal slices** (like a loaf of bread cut into thin slices). Each slice is a small image. You draw them bottom to top, each one moved up a pixel or two. When the whole stack is rotated, every slice is rotated the same angle, which makes the object look 3D.

### 3.1 Rendering algorithm
```
for slice_index, slice_image in enumerate(slices):
    rotated = rotate(slice_image, camera_angle)
    draw rotated at (x, y - slice_index * layer_height)
```
- `layer_height` is typically 1 px (at the low internal resolution).
- A slightly squashed top-down camera gives the "tilted terrace" look.

### 3.2 Performance plan (important in Python)
Rotating every slice every frame is far too slow. Use this:
1. **Pre-bake**: for each stack, generate one finished image per quantized camera angle (e.g. 32 angles = every 11.25 degrees). Do it once at load time or lazily on first use, and cache it.
2. At draw time, pick the baked image for the current angle and blit it once. One blit per object, not 16.
3. If the camera never rotates (recommended for v1), you only need **one** baked image per stack. Do that first.
4. Draw to a small internal surface (480x270), then `pygame.transform.scale` it to the window using nearest-neighbor (integer scale).

### 3.3 Art pipeline options
- **Option A (recommended to start): procedural.** `tools/gen_stacks.py` uses Pillow to draw simple slices from shape recipes (a crop is a column that gets taller and leafier by growth stage). No art skills needed and it keeps everything consistent.
- **Option B: Blender.** Model low-poly objects, then render horizontal cross-section slices with an orthographic camera and a script. You already use Blender, so this is a good upgrade for hero objects (the fella, the house).
- **Option C: hand-drawn slices** in Aseprite or similar (export each layer as a PNG).

**Naming convention:** `assets/stacks/<name>/<name>_00.png ... <name>_NN.png`, plus an optional `<name>.json` with `{"layer_height":1,"pivot":[8,14]}`.

### 3.4 Art style guide
- Slice size: **16x16** for crops and small things, **24x24 to 32x32** for buildings.
- Limited palette: 24 to 32 colors, warm and soft. Define it once in `game/render/palette.py`.
- Soft outlines (darker tint of the fill color, not black).
- Ground tiles are flat, with a few 1 to 3 slice tufts of grass for texture.
- The "wobble": fellas squash and stretch while walking by shifting slices sideways based on height (a sine offset). Cheap and very charming.

---

## 4. Game design summary (what we are building)

**Core loop:** plant -> fellas water, weed and harvest -> crops become items -> sell or process -> gold -> buy land, decorations, new crops, and craft more fellas.

**Systems:**
1. Grid world with owned and locked tiles
2. Crops with growth stages, water needs and weeds
3. Fellas with a task-based AI and per-task skill levels
4. Task assignment UI (which fella does what)
5. Items, carrying and storage
6. Economy: selling and prices
7. Production buildings (processing crops into products)
8. Crafting new fellas
9. Decorations
10. Unlocks and achievements
11. Save/load and offline catch-up
12. Audio, polish, packaging

---

## 5. The phases

Each phase lists: **goal -> steps -> acceptance checks -> a prompt you can paste.**

---

### Phase 1: Window, fixed timestep, pixel scaling
**Goal:** An empty game window that runs at a stable framerate and renders at low internal resolution.

**Steps**
1. Create the project layout and `requirements.txt`, `CLAUDE.md`, `main.py`.
2. `game/app.py`: pygame init, a window (default 1280x720, resizable), an internal surface 480x270.
3. Each frame: draw to the internal surface, scale it up (integer scale, letterboxed) with nearest-neighbor.
4. Implement a fixed-timestep accumulator (`clock.py`): logic ticks at 20 Hz, rendering runs as fast as possible and uses an interpolation alpha.
5. Show an FPS counter (toggle with F3).

**Acceptance**
- Window opens and resizes without blur or stretching.
- FPS counter shows a stable number. Logic tick count is exactly 20 per second.

**Prompt:** *"Read PLAN.md and CLAUDE.md. Do Phase 1 only: project skeleton, window, 480x270 internal surface with integer nearest-neighbor scaling, fixed 20 Hz logic timestep, F3 FPS display. Add a pytest for the clock accumulator."*

---

### Phase 2: Sprite-stack engine
**Goal:** Load and draw stacked sprites with correct depth order.

**Steps**
1. `tools/gen_stacks.py`: generate placeholder stacks with Pillow:
   - `cube` (8 slices, 16x16, solid color)
   - `tree` (trunk plus round canopy, 14 slices)
   - `fella` (body, head, hat, 12 slices)
   - `plot` (a tilled soil tile, 3 slices)
2. `game/render/stack.py`: `StackSprite` class
   - loads slices from a folder, reads optional json (layer_height, pivot)
   - `bake(angle=0)` composites all slices into one `Surface` and caches it
   - `draw(surface, x, y, angle=0)` blits the baked image at the pivot
3. `game/render/renderer.py`: collects drawables each frame, **sorts by y** (then by x), and draws back to front.
4. `game/render/camera.py`: pan with WASD or middle mouse drag, zoom steps (integer scales only).
5. Debug scene: scatter 200 stacked trees, a few cubes, and one rotating cube (angle changes with the mouse wheel) to prove the angle baking works.

**Acceptance**
- Objects look 3D and layered. Depth order is correct when sprites overlap.
- 500 stacked sprites at 60 FPS (due to baking).
- Rotating cube uses cached baked angles (log cache hit rate in debug).

**Prompt:** *"Do Phase 2: write tools/gen_stacks.py producing the placeholder stacks listed, implement StackSprite with baking and an angle cache, a y-sorted renderer, a pan/zoom camera, and a debug scene. Include a benchmark print of the draw time for 500 sprites."*

---

### Phase 3: The grid world and terrace
**Goal:** A tile map where you can see owned and locked land.

**Steps**
1. `tile.py`: `Tile` dataclass (x, y, owned: bool, ground_type, occupant, crop, weeds, wet).
2. `world.py`: `World(width, height)`, starting with a small owned area (e.g. 6x6) in the center. Methods: `in_bounds`, `get`, `neighbors`, `is_walkable`, `can_place`.
3. Render ground: flat tiles with 1 to 3 slice grass tufts for texture. Locked tiles are drawn dim or fogged.
4. Mouse hover highlights a tile. Show tile coordinates in debug.
5. Optional "terrace" feel: add a height value per tile (0, 1, 2) and draw cliff-side stacks so the land looks stepped. Keep it cosmetic in v1.

**Acceptance**
- Camera pans over a 40x40 world. Hover highlight is accurate under any zoom.
- Unit tests for in_bounds, walkable, neighbors.

**Prompt:** *"Do Phase 3: Tile and World classes in game/core, tests, and rendering of the grid with owned vs locked tiles and hover highlight. No gameplay yet."*

---

### Phase 4: Crops
**Goal:** Plant crops that grow through stages.

**Steps**
1. `data/crops.json` with 5 starter crops. Example:
   ```json
   {
     "carrot": {
       "name": "Carrot", "stages": 4, "grow_seconds": 40,
       "water_needed": 2, "sell_price": 3, "seed_cost": 1,
       "unlock_cost": 0, "stack": "crop_carrot"
     }
   }
   ```
2. `crop.py`: state machine `EMPTY -> PLANTED -> GROWING(stage) -> READY -> (harvested -> EMPTY)`.
   - Growth only advances while the tile is **watered**. Water drains over time.
   - Weeds appear randomly (chance per tick) and slow growth until pulled.
3. Procedurally generate one stack per growth stage (taller and leafier each stage). Crop sprite swaps by stage.
4. Debug controls: click a tile to plant, press H to force-harvest, W to water, E to weed (these are temporary, fellas replace them in Phase 5).

**Acceptance**
- Crops visibly grow across stages. Dry crops stall. Weeds block growth.
- Tests: growth timing at 20 Hz, watering rules, weed rules.

**Prompt:** *"Do Phase 4: data-driven crops from data/crops.json, Crop state machine with water and weeds, generated stacks per stage, and temporary click/keys to test. Add pytest for growth math."*

---

### Phase 5: Fellas and the task system (the heart of the game)
**Goal:** Tiny workers automatically do the farm work.

**Steps**
1. `tasks.py`: `Task` types: `PLANT`, `WATER`, `WEED`, `HARVEST`, `CARRY`, `FISH`, `CRAFT`. A `TaskBoard` holds open tasks, generated by scanning the world each second (e.g. a ready crop creates a HARVEST task on that tile).
   - A task can be **claimed** by one fella at a time so two fellas don't pick the same tile.
2. `fella.py`: state machine `IDLE -> CHOOSE_TASK -> PATHFIND -> WORK(duration) -> DONE -> IDLE`.
   - Each fella has an **enabled tasks** set (checkboxes in the UI) and **per-task skill levels** that speed up work and level up with use.
   - Carrying: harvested items go in the fella's hands, then to storage (Phase 6).
3. Pathfinding: A* on the walkable grid (4-way). Cache paths and recompute when a building changes walkability.
4. Task choice: nearest open task among enabled types, with a priority order per fella that the player can change.
5. Rendering: fella stack with the **wobble** offset while walking, a small bobbing animation while working, and tool icons. Direction flips by mirroring the baked sprite.
6. Spawn 2 starter fellas.

**Acceptance**
- With 2 fellas and 12 plots, the farm runs by itself for 10 minutes with no stuck fellas and no double-claimed tasks.
- Tests: task claim and release, A* correctness, no deadlocks when the target becomes invalid (crop removed mid-walk -> task is released and fella goes idle).

**Prompt:** *"Do Phase 5: TaskBoard, Fella state machine, A* pathfinding, task claiming/release on invalidation, per-fella enabled-task flags and skill levels, wobble rendering, and 2 starter fellas. Include pytest for claim/release and A*."*

---

### Phase 6: Items, carrying, storage, and selling
**Goal:** Harvest becomes items, items become gold.

**Steps**
1. `economy.py`: `Inventory` (item_id -> count), `gold`, `sell(item_id, n)`.
2. `data/products.json`: raw crops plus processed products (price, stack).
3. Place a **Storage Crate** and a **Market Stall** (buildings with stacks). Fellas deliver harvest to storage with a CARRY task. Items on the ground are allowed too (a pile stack that grows).
4. Selling: market stall auto-sells stored items on a timer, or the player clicks Sell All.
5. HUD (`hud.py`): gold counter, item counts, a small toast when gold is gained.

**Acceptance**
- The full loop works end to end: plant -> grow -> harvest -> carry -> sell -> gold.
- Tests for inventory math and selling.

**Prompt:** *"Do Phase 6: items and inventory, storage crate and market stall buildings, CARRY tasks, selling, and a HUD with gold. Data-driven from products.json."*

---

### Phase 7: UI (the build menu, fella menu, and shop)
**Goal:** The player controls everything with the mouse.

**Steps**
1. `widgets.py`: small widget kit (Button, Panel, Checkbox, ScrollList, Tooltip), drawn with pixel-style 9-slice panels, using a pixel font.
2. **Fella menu:** click a fella (or open the list) to toggle tasks, set priorities, and see skill levels. **Use a proper scroll area** and make sure scrollbars never overlap clickable rows (a common complaint in this genre).
3. **Seed picker:** choose which crop each plot grows (or "auto-replant same crop").
4. **Build menu:** place, move, and demolish buildings and decorations with a grid ghost preview and a "can place" tint.
5. **Shop:** buy land tiles, unlock crops, buy decorations, with costs and tooltips.
6. Input handling: UI consumes the click first, then the world.

**Acceptance**
- Everything in Phases 4 to 6 is controllable via UI only (no debug keys needed).
- No click-through, no overlapping hit boxes.

**Prompt:** *"Do Phase 7: a small widget library, the fella task menu with scroll, seed picker, build menu with ghost preview, and a shop. UI must eat clicks before they reach the world."*

---

### Phase 8: Land expansion and progression
**Goal:** The farm grows and the game opens up.

**Steps**
1. Buy tiles adjacent to owned land. Price rises with the number of owned tiles (e.g. `base * 1.04^owned`). Fog lifts with a small reveal effect.
2. Crop unlocking: new crops unlock with gold, and some require a previous crop harvested N times.
3. `progression.py` plus `data/achievements.json`: counters (plants harvested, weeds pulled, fellas owned, gold earned, land bought, decorations placed). Show a toast when one completes.
4. Balance spreadsheet pass: write `tools/balance_report.py` that prints gold per minute per crop at a given number of fellas, so you can tune numbers.

**Acceptance**
- Progress feels smooth from 0 to roughly 1 hour of play. The balance script prints the sane income curves.

**Prompt:** *"Do Phase 8: tile purchasing with scaling cost, crop unlock rules, a generic achievements system driven by counters in JSON, and tools/balance_report.py."*

---

### Phase 9: Production buildings and crafting fellas
**Goal:** Processing chains and growing the workforce.

**Steps**
1. `production.py`: a `ProductionBuilding` has input slots, a recipe, a timer, and output. Recipes in `data/buildings.json`:
   ```json
   "jam_press": {
     "recipes": [{"in": {"berry": 3}, "out": {"jam": 1}, "seconds": 30}]
   }
   ```
2. Fellas get new task types: `FEED_BUILDING` (bring inputs) and `COLLECT_OUTPUT`.
3. Buildings: Press, Mill, Cellar (wine, pickles), Beehive, Tree Tap, Sprinkler (auto-waters nearby tiles, which reduces WATER tasks).
4. **Fella crafting:** a Workshop converts specific crops plus "fella parts" into a new fella. Fella types in `data/fella_types.json` (different hats and specialties, speed bonuses).
5. Cap fella count with a soft limit that rises with upgrades, and show performance warnings if the sim slows down.

**Acceptance**
- A complete chain works unattended: berries -> jam -> sold.
- You can craft a fella and see it spawn and start working.

**Prompt:** *"Do Phase 9: data-driven production buildings with recipes, FEED_BUILDING/COLLECT_OUTPUT tasks, sprinkler and tree tap, and a workshop that crafts new fellas from fella_types.json."*

---

### Phase 10: Decorations and the cozy layer
**Goal:** Make it pretty, and make the stack art shine.

**Steps**
1. `data/decorations.json`: fences, lanterns, flowerbeds, benches, ponds, statues (each a stack). Cosmetic only, but counts toward achievements and can give a small "coziness" bonus (optional: +x% sell price).
2. Visual polish with stacks:
   - **Slight sway** on grass, crops, and trees (shear slices by a sine of time * height).
   - **Water ripple** on ponds (animated slice offsets).
   - **Dynamic shadow:** a darkened flat copy of the bottom slices offset to one side.
   - Day/night tint overlay with lantern glow.
   - Particles: dust, sparkles on harvest, falling leaves.
3. Fella idle behaviors: sit on benches, wave, chat (small speech bubble icons).
4. Optional: camera rotation in 32 baked angles (Q/E keys). The baked cache from Phase 2 makes this cheap.

**Acceptance**
- The farm looks alive. FPS stays at 60 with 30 fellas and 400 stacked objects (see Phase 13).

**Prompt:** *"Do Phase 10: decorations from JSON, sway and ripple effects done via per-slice offsets, shadows, day/night tint, harvest particles, and optional Q/E camera rotation using the baked angle cache."*

---

### Phase 11: Save/load and offline progress
**Goal:** Close the game and come back to progress.

**Steps**
1. `save.py`: serialize world, tiles, crops, buildings, fellas (state and skills), inventory, gold, unlocks, achievements, timestamp. JSON with a `version` field plus migrations.
2. Autosave every 60 seconds and on quit. Keep 3 rotating backups. Save to the OS user-data dir (`platformdirs`) and show the path in settings.
3. **Offline catch-up:** on load, compute elapsed time, then run a **simplified headless sim** (capped at e.g. 8 hours) that fast-forwards growth and production using batch math (not 20 Hz ticks) and gives a "While you were away" summary.
4. Safe-write: write to a temp file, then rename.

**Acceptance**
- Save, quit, and reload gives an identical state (a roundtrip test compares them).
- Corrupt or missing save falls back to the backup without crashing.

**Prompt:** *"Do Phase 11: versioned JSON saves with atomic writes and 3 backups, autosave, and offline catch-up with a summary popup. Write a roundtrip pytest."*

---

### Phase 12: Audio, settings, and menus
1. Title screen, pause menu, settings (volume, window mode, UI scale, autosave interval, reduced motion).
2. Music: soft looping tracks (use royalty-free or self-made). SFX: plant, harvest, coin, build, click.
3. A settings file separate from saves. Keybinding remapping (optional).
4. A short in-game tutorial: 5 hint cards (plant, assign, sell, expand, craft). Add an in-game **guide/wiki panel** listing crops and recipes. Players of this genre ask for it a lot.

**Prompt:** *"Do Phase 12: title and pause menus, settings persisted separately, audio manager with volume buses, hint-card tutorial, and an in-game guide listing crops and recipes from the JSON."*

---

### Phase 13: Performance pass (Python needs this)
Run a profiler (`python -m cProfile -o prof.out main.py`, then `snakeviz`) and fix the real bottlenecks. Known wins:
- **Static layer caching:** bake the whole ground into one big surface and redraw only when land changes.
- **Dirty-region or chunk caching** for non-moving objects (buildings and decorations drawn into chunk surfaces, rebuilt only when changed).
- **Only draw on-screen objects** (camera culling).
- **Spatial index** for task lookup (don't scan the full grid every second; keep sets of "needs water" and "ready" tiles that update on events).
- Pathfinding: cache paths, limit the A* nodes per tick, and spread fella updates over frames.
- Slow tick for far-away or idle fellas.
- Use `pygame.Surface.convert_alpha()` on every loaded image.
- Optional, if still too slow: move hot loops to NumPy, or `numba`/Cython.

**Targets:** 60 FPS with 50 fellas and 1,000 plots on a mid laptop. Add a stress-test mode: `python main.py --stress`.

---

### Phase 14: Packaging and release
1. `pyinstaller --onefile --windowed main.py` (include `assets/` and `data/` via a spec file; load via a `resource_path()` helper).
2. Test on a clean machine or VM.
3. Add a version number, a changelog, and an in-game "report a bug" link.
4. Optional: itch.io upload with `butler`.

---

## 6. Data schemas (reference)

**crops.json**
```json
{ "id": { "name": "", "stages": 4, "grow_seconds": 40, "water_needed": 2,
          "weed_chance": 0.01, "sell_price": 3, "seed_cost": 1,
          "unlock_cost": 0, "unlock_requires": null, "stack": "crop_id" } }
```
**fella_types.json**
```json
{ "id": { "name": "", "hat": "straw", "speed": 1.0,
          "task_bonus": {"WEED": 1.2}, "craft": {"carrot": 20, "fella_part": 1} } }
```
**buildings.json**
```json
{ "id": { "name": "", "size": [2,2], "cost": 50, "stack": "bld_id",
          "recipes": [{"in": {}, "out": {}, "seconds": 30}], "aura": null } }
```
Keep IDs lowercase_snake_case and reference stacks by name only.

---

## 7. Testing strategy
- **Headless logic tests** (`pytest`): crop growth, task claim/release, A*, inventory, saves, offline math. Use `SDL_VIDEODRIVER=dummy` for anything that touches pygame.
- **Determinism:** seed all RNG with a world seed so bugs can be replayed.
- **Soak test:** a script that runs 2 hours of simulated time headless and asserts no stuck fellas, no negative inventory, and no crashes.
- **Visual check:** keep a `tools/screenshot.py` that saves a PNG of the scene so changes in the look are easy to compare.

---

## 8. Common pitfalls (tell Claude Code about these)
1. **Rotating slices every frame** will tank the framerate. Always bake.
2. **Float positions and pixel art:** snap blit positions to ints at the internal resolution to avoid shimmering.
3. **Scaling:** never scale with smoothing. Use integer scales and nearest-neighbor.
4. **Task double-claims:** always release tasks if the target becomes invalid.
5. **Logic tied to FPS:** use the fixed timestep for everything in `core/`.
6. **Saves breaking:** version them from day one.
7. **UI scroll bars covering buttons** (a real complaint in similar games). Reserve padding for scroll bars.
8. **Too much data in code.** Put it in JSON.

---

## 9. Stretch goals
- Fishing (fish tiles, fishing skill, fish products)
- Seasons and weather (rain waters crops, winter slows growth)
- Fella personalities and idle chatter
- Photo mode (hide the UI, rotate the camera, save a screenshot)
- Mod support (drop-in JSON plus stack folders)
- Steam or itch.io release with achievements

---

## 10. Suggested first message to Claude Code
> Read PLAN.md and CLAUDE.md. We're building "Tiny Plots", a Python/pygame-ce idle farming game with sprite-stacked art. Do **Phase 1 only**. When it works, run the tests, tell me exactly how to run it, and stop. Don't start Phase 2 until I say so.
