# Spec 001 — Core Foundation, D&D 5e Dice/Rules Engine & Playable Combat Prototype

- **Identifier:** `spec-001`
- **Title:** Core Foundation, D&D 5e Dice/Rules Engine & Playable Combat Prototype
- **Mode:** `full` — Establishes the project skeleton, pure-Python D&D 5e rules/dice engine, data-driven JSON schemas (races, classes, enemies, actions), and the first playable `pygame-ce` combat loop.
- **Status:** `Complete` (explicitly approved by user on 2026-12-24; completed 2026-12-24)

---

## Context — Playable Milestones Roadmap

The full prototype vision (character creation, tavern party hub, random-enemy dungeon mission with branching dice-driven events, progression, tactical grid evolution, and future Event Builder) is intentionally split into playable, testable milestones, each delivered as its own spec:

1. **M1 (`spec-001`, this spec):** Project foundation + D&D 5e core (dice, ability scores, modifiers, checks, distance-free turn-based combat) + data-driven JSON schemas (including asset keys) + **playable 1-encounter combat arena in `pygame-ce`**.
2. **M2 (`spec-003`):** D&D 5e Character Creation (race, class, ability scores) + **Tavern Hub** (recruit other class companions into the party, inspect sheets, rest, launch mission).
3. **M3 (`spec-004`):** **Data-driven Branching Event & Skill-Check Engine** (JSON schema designed for a future Event Builder: narrative nodes, choices, attribute/skill dice rolls, multiple outcomes, flags, and combat triggers) + playable Event UI.
4. **M4 (`spec-005`):** **Full Dungeon Mission** (multi-room progression, random enemy encounter tables, mixing narrative events + traps/checks + combat + multiple mission endings returning to the Tavern).
5. **M5 (`spec-006`):** **D&D 5e Progression & Persistence** (XP, level-up, basic loot/equipment, save/load).
6. *(Future Milestones — with dedicated planning & research):* **Tactical Grid & Distance Combat** (introducing positioning, movement speed, and range) and **Event Builder** tool authoring directly into M3's JSON event schema.

---

## Summary

Bootstrap the `dnd-2d` Python/`pygame-ce` project and deliver **Milestone 1**: a pure-Python D&D 5e-style dice, character/enemy stats, and distance-free turn-based combat engine backed by external JSON data files, paired with a minimal playable `pygame-ce` combat arena rendered with geometric `pygame-ce` placeholders structured for seamless future replacement by real visual assets.

---

## Outcome

- Running `pytest` validates the D&D 5e dice roller, ability modifiers, skill/ability checks, JSON data loaders, and full turn-based combat resolution deterministically (with zero `pygame` imports in the core engine).
- Running the game launches a `pygame-ce` window displaying a playable turn-based skirmish (using clean geometric placeholder shapes, HUD, initiative/turn order, action buttons, and a live dice/combat log) where the player can play an encounter to victory or defeat and restart with a new randomized enemy group.
- Adding a new enemy or basic action requires editing/adding JSON data files rather than modifying combat engine code.
- Visual rendering resolves entities via asset identifiers (`sprite_id` / visual keys) through a dedicated renderer/asset layer so real sprites can replace geometric placeholders in the future without changing core logic or scene flow.

---

## Acceptance Criteria

1. **Project Bootstrap**
   - `pyproject.toml` defines the project with `pygame-ce` (runtime) and `pytest` (dev), runnable on Windows PowerShell.
   - Clean package layout separates pure game logic (`src/dnd2d/core/`, `src/dnd2d/data_loader/`) from presentation (`src/dnd2d/ui/`).
   - No module under `src/dnd2d/core/` or `src/dnd2d/data_loader/` imports `pygame`.
2. **D&D 5e Dice & Checks Engine (Pure Python, `pytest`)**
   - Supports standard dice expressions (`NdS+M`, e.g., `1d20`, `2d6+3`, `1d8-1`), advantage, disadvantage, critical hit (natural 20), and critical miss (natural 1), using an injectable `random.Random` for deterministic tests.
   - Implements the 6 D&D 5e ability scores (`STR`, `DEX`, `CON`, `INT`, `WIS`, `CHA`), modifier calculation `floor((score - 10) / 2)`, proficiency bonus, and generic ability/skill checks (`d20 + mod + proficiency vs DC`) reusable by both combat and future narrative events.
3. **Data-Driven Content Schemas (JSON + Validation, `pytest`)**
   - External JSON files under `data/` define starter **races** (Human, Elf, Dwarf, Halfling), **classes** (Fighter, Wizard, Rogue, Cleric), **actions/abilities**, **enemies** (Goblin, Skeleton, Orc, Bandit, Giant Rat), and an **encounter pool**.
   - Character/enemy entries include a visual asset key (e.g., `sprite_id`) so real art assets can later be plugged in by ID.
   - Loader validates schemas and cross-references (e.g., an enemy referencing an unknown action ID raises a clear validation error).
4. **Distance-Free Turn-Based Combat Engine (Pure Python, `pytest`)**
   - Rolls initiative (`1d20 + DEX mod`) to establish turn order.
   - Supports party vs. enemies turn cycling with no distance/grid restrictions, attack rolls (`1d20 + attack bonus vs AC`), damage rolls (doubling damage dice on nat 20), healing/defensive actions, HP clamping, defeated state, and victory/defeat detection.
   - Simple data-driven enemy AI selects valid targets/actions deterministically when given a seeded RNG.
   - Every roll and action produces structured combat log events (showing raw die roll, modifiers, total, and outcome).
5. **Playable `pygame-ce` Combat Arena & Asset-Ready Rendering (Headless Smoke + Manual Playtest)**
   - Launches a window showing party members, randomized enemies from the encounter pool, HP/AC bars, active turn indicator, clickable action/target controls (and/or keyboard shortcuts), and a live dice & combat log.
   - Visual rendering goes through a clean asset/sprite provider layer that renders distinct `pygame-ce` geometric placeholder shapes by `sprite_id` when no image file is present, and is ready to load/cache real image assets later without scene rewrites.
   - Supports playing a full fight to Victory or Defeat and pressing a button/key to start a new randomized fight.
   - Passes a headless smoke check (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) initializing the combat scene and stepping frames without error.

---

## Proposed Plan

- **Project layout:**
  - `pyproject.toml`, `.gitignore`
  - `data/`: `races.json`, `classes.json`, `actions.json`, `enemies.json`, `encounters.json`
  - `src/dnd2d/core/`:
    - `dice.py` (dice parser, `roll()`, advantage/disadvantage, structured `RollResult`)
    - `rules.py` (6 D&D 5e ability scores, modifiers, proficiency, generic `skill_check()`)
    - `models.py` (dataclasses for `Race`, `CharacterClass`, `Action`, `Combatant`, `CombatEvent`, `CombatState`, including `sprite_id`)
    - `combat.py` (initiative, distance-free turn manager, action resolution, simple enemy AI, victory/defeat conditions)
  - `src/dnd2d/data_loader/`:
    - `loader.py` (loads and validates JSON registries from `data/` using `pathlib.Path` and stdlib `json`)
  - `src/dnd2d/ui/`:
    - `assets.py` (sprite provider/cache by `sprite_id` with `pygame-ce` geometric placeholder fallback, ready for real image assets later)
    - `app.py` (main `pygame-ce` loop with clamped `dt` and scene host)
    - `combat_scene.py` (playable combat arena, HP/AC cards, action & target selection, live dice/combat log, Victory/Defeat + Retry)
  - `src/dnd2d/main.py` (entry point `python -m dnd2d`)
  - `tests/`: `test_dice.py`, `test_rules.py`, `test_loader.py`, `test_combat.py`, `test_smoke_ui.py`
- **Verification strategy:**
  - `pytest` TDD for `dice.py`, `rules.py`, `models.py`, `loader.py`, `combat.py`, and integrity validation of real `data/*.json` files.
  - Headless smoke test (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) verifying `combat_scene.py` initializes, ticks, and renders without error.
  - Manual Playtest Checklist for visuals, click/keyboard controls, dice log readability, and combat pacing.

---

## Data & Extensibility Impact

- Introduces the foundational JSON schemas (`races`, `classes`, `actions`, `enemies`, `encounters`) that M2 (Character Creation & Tavern), M3 (Branching Events), M4 (Dungeon), and M5 (Progression) will build upon.
- Every visual entity carries a `sprite_id` resolved by `ui/assets.py`, decoupling data and simulation from whether visuals are geometric placeholders or real sprite sheets.
- `rules.skill_check()` and `RollResult` are designed from day 1 to be shared between combat and future narrative event checks.

---

## Resolved Decisions & Assumptions

- **Combat positioning (M1):** Distance does not exist in M1 (no grid; party side vs. enemy side). Tactical grid and distance rules will be planned and researched in a dedicated future milestone.
- **Starter content (confirmed):**
  - 4 Races: Human, Elf, Dwarf, Halfling.
  - 4 Classes: Fighter, Wizard, Rogue, Cleric (level 1 stats + 2–3 iconic actions/spells each).
  - 5 Enemies: Goblin, Skeleton, Orc, Bandit, Giant Rat (drawn randomly via encounter pools).
- **Data format (confirmed):** JSON via Python standard library `json`.
- **Art (confirmed):** `pygame-ce` geometric placeholder shapes via `ui/assets.py`, structured for drop-in replacement by real image assets later.

---

## Constraints

- Python 3.11+, `pygame-ce` (never legacy `pygame`), `pytest` for dev/tests.
- Strict separation: zero `pygame` imports inside `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- **Language policy:** Everything committed to the repository (source code, comments, docstrings, tests, data files, specs, plans, QA/audit/completion reports, and Conventional Commit messages) must be written in **English**. Chat conversation with the user remains in Portuguese.
- **Git workflow:** agent never runs `git commit` or `git push`; always suggest the Conventional Commits message (in English) and exact files/folders for the user to commit manually.

---

## Non-Goals (Deferred to Later Milestones)

- Tactical grid, movement speed, and melee/ranged distance rules (future milestone with dedicated planning and research).
- Character creation UI and Tavern hub (M2).
- Branching narrative events, traps, and dialogue choices (M3).
- Multi-room dungeon map and full mission loop (M4).
- XP, leveling up, inventory/equipment, and save/load (M5).
- Visual Event Builder editor (future milestone).
- Real sprite/tileset/audio art assets (placeholders via `ui/assets.py` for M1).

---

## Open Questions

None — all material ambiguities for `spec-001` are resolved and the spec is `Approved`.
