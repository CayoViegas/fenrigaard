# Spec 004 — Data-Driven Branching Events Engine, In-Combat Surrender & Tavern-to-Cavern Journey

- **Identifier:** `spec-004`
- **Title:** Data-Driven Branching Events Engine, In-Combat Surrender & Tavern-to-Cavern Journey
- **Mode:** `full` — Introduces the pure-Python branching narrative & skill-check event engine (schema designed for the future Event Builder), data-driven last-standing enemy surrender in combat (`1 HP` + post-battle dialogue), story flags in `CampaignState`, a playable 4-stage journey from inside the Tavern through the Whispering Forest to the Cavern Gate, atmospheric procedural scene backdrops, and seamless Event ↔ Combat transitions.
- **Status:** `Complete` (explicitly approved and completed on 2026-12-25)

---

## Summary

Deliver **Milestone 3**: build a reusable, JSON-driven **Branching Event & Skill-Check Engine** inspired by *Baldur's Gate 3* and *Fallout: New Vegas*, enhanced with a **data-driven in-combat surrender mechanic** (when a designated enemy type is the last enemy defeated, their HP stops at `1` instead of `0` and triggers a post-battle dialogue branch), paired with a playable **4-stage journey starting inside the Tavern, crossing the Whispering Forest, and reaching the Cavern Gate** with atmospheric procedural `pygame-ce` backdrops.

---

## Outcome

- From the **Tavern Hub** (with a full `4/4` party), clicking **Embark on Journey** launches a 4-stage branching journey:
  1. **Tavern Rumors & Preparation (`tavern_rumors`, inside the Tavern):** gather intel or supplies before leaving, unlocking real information/reward advantages (`knows_ambush_spot`, `knows_shrine_secret`, or party fortification) for the road ahead.
  2. **Forest Crossroads Ambush (`forest_crossroads`):** negotiate, scout, use Ranger/Druid skills, exploit Tavern intel, or fight (`goblin_ambush` — where defeating a designated Goblin **last** triggers a **1 HP surrender** and post-battle interrogation dialogue!).
  3. **Overgrown Wayside Shrine (`wayside_shrine`):** decipher runes (enhanced by Tavern map intel), disarm a snare (`[ROGUE]` Advantage), pray (`[CLERIC / PALADIN]`), or cross cautiously; non-combat trap damage clamps at `1 HP` minimum.
  4. **The Cavern Gate (`cavern_gate`):** use intel/passwords earned from earlier events or a surrendered captive, force the side-grate (`[STR]`), bluff (`[CHA]`), or assault the gate guards (`raider_warband`) to reach the threshold of Milestone 4's dungeon.
- Each event renders an atmospheric procedural scene banner (`art_id`, drop-in ready for `assets/scenes/<art_id>.png`), narrative text, party-member roller selection (highlighting modifiers & Advantage), and the **BG3-style animated d20 showcase** with explicit **`Continue [Space]`** confirmation.
- All event traversal, condition checks, story flags, and last-standing enemy surrender rules live in pure Python with zero `pygame` imports and full `pytest` TDD coverage.

---

## Acceptance Criteria

1. **Event Builder-Ready JSON Schema & Loader Validation (`data/events.json`, `data/encounters.json`, `pytest`)**
   - Pure-Python dataclasses in `src/dnd2d/core/models.py`:
     - `EventEffect`: optional `hp_delta_actor`, `hp_delta_party`, `set_flags`, `clear_flags`.
     - `EventOutcome`: `next_node_id` (or `None` to end the event), `outcome_text`, `effects: EventEffect`, optional `trigger_combat_pool_id`, optional `on_victory_node_id`, optional `on_surrender_node_id`.
     - `EventCheck`: `ability: Ability`, `dc: int`, optional `advantage_classes: tuple[str, ...]`, optional `advantage_races: tuple[str, ...]`, optional `advantage_flags: tuple[str, ...]`, `success: EventOutcome`, `failure: EventOutcome`, optional `critical_success: EventOutcome`, optional `critical_failure: EventOutcome`.
     - `EventChoice`: `id`, `label`, `description`, optional `required_flags`, optional `forbidden_flags`, optional `required_classes`, optional `required_races`, and either `check: EventCheck` OR direct `outcome: EventOutcome`.
     - `EventNode`: `id`, `title`, `speaker` (optional), `art_id`, `text`, `choices: tuple[EventChoice, ...]`, `is_terminal: bool = False`.
     - `NarrativeEvent`: `id`, `title`, `entry_node_id`, `nodes: dict[str, EventNode]`.
     - Optional `surrender_enemy_id: str | None = None` on `EncounterPool` (in `data/encounters.json`), plus `surrender_enemy_id` and `surrendered_enemy_id` on `CombatState`.
   - `data/events.json` defines the 4-stage journey (`tavern_rumors` → `forest_crossroads` → `wayside_shrine` → `cavern_gate`) in `journey_order`, including a post-battle surrender dialogue branch (`on_surrender_node_id`) on `forest_crossroads`.
   - `src/dnd2d/data_loader/loader.py` validates `data/events.json` and `EncounterPool.surrender_enemy_id` (checking all cross-references to `enemies.json`, `encounters.json`, `classes.json`, `races.json`, valid `next_node_id` / `on_victory_node_id` / `on_surrender_node_id`, valid `ability`, and `dc >= 1`).
2. **In-Combat Last-Standing Surrender Mechanic (`src/dnd2d/core/combat.py`, `pytest`)**
   - When `CombatState.surrender_enemy_id` is set (populated from `EncounterPool.surrender_enemy_id` when starting combat from a pool):
     - If an enemy whose `template_id == state.surrender_enemy_id` takes lethal damage (`hp <= 0`) **and** all other enemies are already defeated (`0 HP`), its HP is clamped to **`1`** instead of `0`, `state.surrendered_enemy_id` is set to that combatant's `id`, `state.outcome` transitions to `CombatOutcome.VICTORY`, and an `enemy_surrender` `CombatEvent` is logged.
     - If that enemy is defeated *earlier* while other enemies are still alive, it dies normally (`0 HP`) and surrender does **not** trigger.
     - Existing combat encounters without `surrender_enemy_id` behave identically to M1/M2.
3. **Pure-Python Branching Event Engine & Story Flags (`src/dnd2d/core/events.py`, `src/dnd2d/core/party.py`, `pytest`)**
   - Add `story_flags: set[str]` to `CampaignState` (persisting across events and returning to the Tavern).
   - Pure-Python `events.py` (zero `pygame` imports, deterministic with injectable `random.Random`):
     - `get_available_choices(node, campaign)` evaluating `required_flags`, `forbidden_flags`, `required_classes`, and `required_races` against the active party.
     - `get_check_mode(check, actor, campaign)` granting `RollMode.ADVANTAGE` when the chosen party member matches `advantage_classes` / `advantage_races` OR `campaign.story_flags` contains any of `advantage_flags` (e.g., Tavern intel granting Advantage on a forest check!).
     - `resolve_choice(event, node_id, choice_id, campaign, *, actor_id=None, rng=None) -> EventResolution`: runs `rules.skill_check()` when applicable, applies `EventEffect` (non-combat trap damage strictly clamped at `1 HP` minimum; healing clamped at `max_hp`; sets/clears flags), and returns `EventResolution`.
     - `JourneyState` tracking current stage index across `journey_order`, active event/node, and pending combat return target (`on_victory_node_id` vs `on_surrender_node_id`).
4. **Atmospheric Procedural Scene Art Layer (`src/dnd2d/ui/scene_art.py`)**
   - `SceneArtProvider` checks `assets/scenes/<art_id>.png` first (via `pathlib.Path`), caching loaded images for future drop-in art.
   - Falls back to layered procedural `pygame-ce` atmospheric illustrations with subtle clamped-`dt` animations for `tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`, and a deterministic fallback for any future `art_id`.
5. **Playable `EventScene`, Surrender Feedback & Journey Flow (`src/dnd2d/ui/event_scene.py`, `dice_showcase.py`, `combat_scene.py`, `tavern_scene.py`, `app.py`)**
   - Extend `DiceShowcase` with `start_skill_check(...)` (for EventScene ability rolls) and surrender callout support (`SURRENDERED!` popup/badge in `CombatScene` when `enemy_surrender` fires).
   - `EventScene` displays the atmospheric banner (`art_id`), stage indicator (`Stage X/4`), speaker/title, narrative text, clickable party-member roller strip (highlighting modifiers and Advantage), choice buttons with `[ABILITY DC]` / `[ADV]` / `[CLASS]` / `[FLAG]` tags, and the BG3-style d20 showcase with explicit **`Continue [Space]`**.
   - `GameApp` routes `CharCreationScene → TavernScene ↔ EventScene ↔ CombatScene`:
     - On Combat **Victory**, if `combat_state.surrendered_enemy_id` is set and `on_surrender_node_id` exists, transitions into the **post-battle surrender dialogue node**; otherwise transitions to `on_victory_node_id`.
     - On Combat **Defeat**, returns safely to `TavernScene` (stabilizing fallen heroes at `1 HP`).
     - Completing Stage 4 (`cavern_gate`) shows the **Cavern Gate Reached** journey summary (listing story flags earned) and returns to `TavernScene`.
   - Headless smoke tests (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) verify `SceneArtProvider`, `EventScene`, in-combat surrender routing to post-battle dialogue, and full `GameApp` journey transitions.

---

## Proposed Plan

- **`task-006` — Event Schema, Last-Standing Surrender Core, 4-Stage Journey JSON & Pure-Python Event Engine (`pytest` TDD):**
  - Update `src/dnd2d/core/models.py` (event dataclasses, `EncounterPool.surrender_enemy_id`, `CombatState.surrender_enemy_id` / `surrendered_enemy_id`, `GameData.events` / `journey_order`).
  - Update `src/dnd2d/core/party.py` (add `story_flags: set[str]` to `CampaignState`).
  - Update `src/dnd2d/core/combat.py` (implement last-standing enemy surrender to `1 HP` + `enemy_surrender` event + `CombatOutcome.VICTORY`, preserving all existing combat tests).
  - Update `data/encounters.json` (set `surrender_enemy_id: "goblin"` on `goblin_ambush`) and create `data/events.json` (4-stage journey: `tavern_rumors` → `forest_crossroads` with `on_surrender_node_id` interrogation dialogue → `wayside_shrine` → `cavern_gate`).
  - Update `src/dnd2d/data_loader/loader.py` to load and strictly validate `events.json` and `surrender_enemy_id`.
  - Create `src/dnd2d/core/events.py` (`get_available_choices`, `get_check_mode`, `resolve_choice`, `JourneyState`).
  - Write `pytest` TDD unit tests in `tests/test_events.py` and expand `tests/test_combat.py`, `tests/test_loader.py`, and `tests/test_party.py`.
- **`task-007` — Atmospheric Procedural Scene Art, `EventScene` UI, Surrender Visuals & Journey Navigation (`pygame-ce` Smoke + Playtest):**
  - Create `src/dnd2d/ui/scene_art.py` (`SceneArtProvider` with disk PNG lookup + animated procedural `tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`).
  - Update `src/dnd2d/ui/dice_showcase.py` (add `start_skill_check(...)` + `SURRENDERED!` badge support).
  - Create `src/dnd2d/ui/event_scene.py` (`EventScene` with atmospheric banner, narrative panel, party roller strip, choice tags, and BG3 d20 showcase).
  - Update `src/dnd2d/ui/tavern_scene.py` (add `tavern_hearth` atmospheric backdrop + **Embark on Journey** and **Quick Skirmish** buttons), `src/dnd2d/ui/combat_scene.py` (support `encounter_pool_id`, `SURRENDERED!` popup/banner callout, and custom return button label), and `src/dnd2d/ui/app.py` (route `TavernScene ↔ EventScene ↔ CombatScene`, honoring `on_surrender_node_id` vs `on_victory_node_id`).
  - Expand `tests/test_smoke_ui.py` for `SceneArtProvider`, `EventScene`, surrender-to-dialogue routing, and full headless journey flow.
- **Verification strategy:**
  - `pytest` TDD for all event schema validation, flag/class/race conditions, Advantage, trap `1 HP` clamp, last-standing surrender (`1 HP` vs earlier kill `0 HP`), and journey progression.
  - Headless `SDL_VIDEODRIVER=dummy` smoke tests for `SceneArtProvider`, `EventScene`, and Event ↔ Combat surrender flow.
  - Manual Playtest Checklist for playing all 4 stages from Tavern Rumors to the Cavern Gate (including triggering a last-standing Goblin surrender!).

---

## Data & Extensibility Impact

- Establishes `data/events.json` (including `on_surrender_node_id` and `advantage_flags`) and `EncounterPool.surrender_enemy_id` as reusable data-driven hooks for Milestone 4's dungeon and the future visual **Event Builder**.
- Establishes `assets/scenes/<art_id>.png` in `SceneArtProvider` alongside `assets/sprites/<sprite_id>.png` in `AssetProvider`.

---

## Resolved Decisions & Assumptions

- **Journey Scope (confirmed):** 4 connected narrative stages starting **inside the Tavern** (`tavern_rumors`, granting intel/reward advantages) → **Forest Crossroads** (`forest_crossroads`) → **Wayside Shrine** (`wayside_shrine`) → **Cavern Gate** (`cavern_gate`).
- **In-Combat Surrender (confirmed):** Designated enemy template (`surrender_enemy_id`) defeated **last** drops to **`1 HP`** instead of `0 HP`, ends combat in Victory, and triggers a post-battle dialogue node (`on_surrender_node_id`).
- **Trap Damage Clamp (confirmed):** Non-combat trap damage in events clamps at **`1 HP`** minimum.
- **Art (confirmed):** Procedural atmospheric `pygame-ce` backdrops via `SceneArtProvider`, ready for future drop-in PNG assets.

---

## Constraints

- Python 3.11+, `pygame-ce`, `pytest`.
- Strict separation: zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- English-only repository content (code, comments, UI text, JSON data, tests, harness artifacts, Conventional Commits).
- Agent never runs `git commit` or `git push`.

---

## Non-Goals (Deferred to Later Milestones)

- Multi-room dungeon map inside the cavern (`spec-005` / Milestone 4).
- XP, leveling up, inventory/loot items, and save/load to disk (`spec-006` / Milestone 5).
- Visual Event Builder editor UI (future milestone authoring directly into `data/events.json`).
- Tactical grid combat (future milestone with dedicated research).

---

## Open Questions

None — all decisions for `spec-004` are resolved. Ready for explicit user approval (`Draft → Approved`).
