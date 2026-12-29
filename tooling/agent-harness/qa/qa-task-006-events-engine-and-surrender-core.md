# QA Report — Task 006: Event Builder Schema, In-Combat Surrender Core, 4-Stage Journey Data & Pure-Python Events Engine

- **Task:** `tooling/agent-harness/tasks/task-006-events-engine-and-surrender-core.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-004-branching-events-and-forest-journey.md`
- **Reviewer Role:** `qa-reviewer`
- **Verdict:** **Pass**

---

## Independent Verification Summary

- **Automated (`pytest`):** Executed `python -m pytest -v` independently on Windows (Python 3.14.4, `pytest 9.2.0`): **122 passed in 1.44s** (0 failed, 0 skipped).
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`):** Existing UI smoke suite (`tests/test_smoke_ui.py`) ran and passed as part of `pytest` with no regressions.
- **User Playtest Needed:** Not applicable for `task-006` (pure logic, data schema, and JSON content only; Pygame presentation and playtest verification belong to `task-007`).

---

## Acceptance Criteria & Architecture Checklist

1. **Event Builder-Ready Domain Models (`src/dnd2d/core/models.py`):** **Pass**
   - Added `EncounterPool.surrender_enemy_id`, `CombatState.surrender_enemy_id`, and `CombatState.surrendered_enemy_id`.
   - Added frozen pure-Python dataclasses `EventEffect`, `EventOutcome`, `EventCheck`, `EventChoice`, `EventNode`, and `NarrativeEvent`, plus `GameData.events` and `GameData.journey_order` with backwards-compatible defaults.
2. **Campaign Story Flags (`src/dnd2d/core/party.py`):** **Pass**
   - Added `story_flags: set[str] = field(default_factory=set)` to `CampaignState` with per-campaign isolation verified in `tests/test_party.py`.
3. **In-Combat Last-Standing Surrender (`src/dnd2d/core/combat.py`):** **Pass**
   - `start_combat(...)` accepts optional `surrender_enemy_id` and persists it on `CombatState`.
   - `_should_surrender(...)` and `_apply_damage_and_check_defeat(...)` clamp a designated last-standing enemy to `1 HP`, set `state.surrendered_enemy_id` and `CombatOutcome.VICTORY`, and emit `enemy_surrender` + `combat_end` (covering both standard and `auto_hit` attacks).
   - Confirmed that defeating the designated enemy while another enemy is still alive resolves normally at `0 HP` with `defeated` and no surrender.
4. **4-Stage Journey & Encounter Data (`data/encounters.json`, `data/events.json`):** **Pass**
   - `goblin_ambush` sets `"surrender_enemy_id": "goblin"`.
   - `data/events.json` defines `journey_order: ["tavern_rumors", "forest_crossroads", "wayside_shrine", "cavern_gate"]` starting in the Tavern (`tavern_hearth`), paying off Tavern intel (`knows_ambush_spot`, `knows_shrine_secret`), wiring `on_victory_node_id` and `on_surrender_node_id` on `forest_crossroads` with post-battle captive interrogation, clamping shrine trap damage via `-3 HP` non-combat effects, and paying off scout/captive flags at `cavern_gate`.
5. **Loader Cross-Reference Validation (`src/dnd2d/data_loader/loader.py`):** **Pass**
   - Validates `EncounterPool.surrender_enemy_id` against `enemies.json`.
   - Validates `data/events.json` thoroughly: unique event/node/choice IDs, non-empty `journey_order`, intra-event node references (`entry_node_id`, `next_node_id`, `on_victory_node_id`, `on_surrender_node_id`), choice `check` vs. `outcome` mutual exclusivity, `dc >= 1`, valid `Ability`, and cross-references to `encounters.json`, `classes.json`, and `races.json`.
6. **Pure-Python Events Engine (`src/dnd2d/core/events.py`):** **Pass**
   - Implements `ChoiceAvailability`, `EventResolution`, `get_available_choices`, `get_check_mode`, `resolve_choice` (with strict `1 HP` clamp on non-combat damage and `max_hp` clamp on healing), and `JourneyState` (including surrender vs. normal victory combat return routing).
7. **Architecture, Scope & Repository Rules:** **Pass**
   - Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/` (verified via AST tests and direct inspection).
   - All logic tests use deterministic/injectable RNG (`FixedRandom` / seeded `random.Random`).
   - All modified/created files, data, comments, and tests are strictly in English with clean, minimal diffs.

---

## Findings & Required Fixes

None. `task-006` is approved and marked `Complete`.
