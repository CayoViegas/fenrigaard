# Skill: Pygame-CE Turn-Based RPG

## Definition

Build a clean, testable, and highly extensible 2D turn-based RPG in Python with `pygame-ce`, where expanding story, encounters, items, and enemies is effortless and low-risk.

## Core Architecture Rules

### 1. Strict Simulation vs. Presentation Separation
- Keep **pure game logic** (combat rules, turn order, grid coordinates/pathfinding/range, stats, status effects, inventory, story/dialogue state machine, save/load, content loaders) in pure Python modules with **zero `pygame` imports**.
- Keep **`pygame-ce` presentation** (window/display, rendering, sprites, animations, HUD/UI layout, camera, audio, raw input mapping) in a thin outer layer that reads immutable/structured state or events from the simulation and dispatches high-level player intents back to it.
- Never bury combat formulas, AI decisions, or story progression inside draw loops or Pygame event handlers.

### 2. Data-Driven Extensibility (First-Class Requirement)
- Store game content — **enemies, abilities/skills, items, encounters/maps, dialogues, quests, and story branches** — in external structured data files (prefer standard-library `json` or `tomllib`/TOML unless the repo adopts another format).
- Validate loaded data at load time with clear, actionable error messages (missing fields, invalid references, out-of-range values).
- Model reusable behaviors/effects/triggers referenced by data rather than hardcoding enemy names or story chapters in engine `if/elif` chains.
- Adding a new enemy, encounter, or story branch should require adding/editing data files (and optional assets), not modifying core combat or scene engine code.

### 3. Deterministic Turn & Grid Logic
- Inject RNG (`random.Random`) into dice rolls, hit/crit calculations, enemy AI choices, and loot generation so unit tests and bug reproductions are 100% deterministic.
- Represent grid positions, turn phases, action results, and combat log events as explicit data structures (`dataclass` / `Enum`), making state transitions easy to inspect, render, and animate.

### 4. Pygame-CE Hygiene
- Use `pygame-ce` (not legacy `pygame`) and prefer modern `pygame-ce` APIs (`pygame.Vector2`, `pygame.FRect`, etc.) consistently with repository conventions.
- Pass and clamp `dt` (delta time in seconds) for animations, tweens, and camera interpolation so frame-rate spikes never corrupt visuals.
- Load and cache assets (sprites, tilesets, fonts, sounds) via a simple asset loader/cache using `pathlib.Path` — never load files from disk inside the render loop.
- Provide clean placeholder rendering (colored shapes/tiles/labels) during prototyping so features work end-to-end before final pixel art exists.

### 5. Pragmatic Testing for Games
- **Pure logic & data loaders**: test thoroughly with `pytest` (including schema validation and content integrity checks on real game data files).
- **Pygame rendering / UI / input / audio**: do **not** write brittle unit tests that mock `pygame.Surface` or `pygame.draw`. Instead, run a headless smoke test (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) when practical to verify startup/scene transitions don't crash, and hand off visual/feel checks via a clear manual Playtest Checklist.
