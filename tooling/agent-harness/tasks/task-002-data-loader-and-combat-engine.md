# Task 002 — Data-Driven JSON Registries, Loader & Turn-Based Combat Engine

- **Identifier:** `task-002`
- **Parent Spec:** `tooling/agent-harness/specs/spec-001-core-foundation-and-dice-combat.md`
- **Depends On:** `task-001`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

## Scope

1. Create starter JSON registries under `data/` (English, clean, extensible):
   - `data/races.json`: 4 races (`human`, `elf`, `dwarf`, `halfling`) with ability bonuses and description.
   - `data/actions.json`: melee, ranged, spell, healing, and defensive actions (e.g., `longsword_strike`, `second_wind`, `shield_bash`, `fire_bolt`, `magic_missile`, `arcane_ward`, `dagger_stab`, `sneak_strike`, `evade`, `mace_smite`, `cure_wounds`, `sacred_flame`, `scimitar_slash`, `rusty_blade`, `greataxe_cleave`, `club_smash`, `rat_bite`). Each action declares `id`, `name`, `action_type` (`attack`, `heal`, `defend`), `target_side` (`enemy`, `ally`, `self`), `ability`, `damage_dice` or `heal_dice`, `attack_bonus_override` (optional), `auto_hit` (optional for Magic Missile), `ac_bonus` (for defend), `description`.
   - `data/classes.json`: 4 classes (`fighter`, `wizard`, `rogue`, `cleric`) with `id`, `name`, `sprite_id`, `hit_die`, `base_ac`, `base_abilities`, `proficient_abilities`, `action_ids`, `description`.
   - `data/enemies.json`: 5 enemies (`goblin`, `skeleton`, `orc`, `bandit`, `giant_rat`) with `id`, `name`, `sprite_id`, `max_hp`, `ac`, `abilities`, `attack_bonus`, `action_ids`, `cr`, `description`.
   - `data/encounters.json`: encounter pools referencing enemy IDs with min/max counts and weights so encounters are randomized cleanly.
2. Implement `src/dnd2d/data_loader/__init__.py` and `src/dnd2d/data_loader/loader.py`:
   - Pure Python (zero `pygame` imports), using `pathlib.Path` and stdlib `json`.
   - `load_game_data(data_dir: Path) -> GameData`: loads and validates all 5 JSON files, raising clear `ValueError` on missing required fields, invalid dice expressions, duplicate IDs, or broken cross-references (e.g., class/enemy referencing unknown action ID, encounter referencing unknown enemy ID).
3. Implement `src/dnd2d/core/combat.py`:
   - Pure Python (zero `pygame` imports), deterministic with injected `random.Random`.
   - `build_starter_party(data: GameData) -> list[Combatant]`: builds a 4-member starter party (one of each starter class + race) from JSON data.
   - `roll_encounter(data: GameData, rng: random.Random, pool_id: str | None = None) -> list[Combatant]`: generates a randomized enemy group from `encounters.json`.
   - `start_combat(party: list[Combatant], enemies: list[Combatant], data: GameData, rng: random.Random) -> CombatState`: rolls initiative (`1d20 + DEX mod`, tie-breaking deterministically), sets turn order, records initiative events in `CombatState.log`.
   - `get_active_combatant(state: CombatState) -> Combatant`
   - `get_valid_targets(state: CombatState, actor: Combatant, action: Action) -> list[Combatant]`
   - `perform_action(state: CombatState, action_id: str, target_id: str, data: GameData, rng: random.Random) -> list[CombatEvent]`:
     - Validates active actor, action ownership, and valid target.
     - Resolves attack (`1d20 + attack bonus vs effective AC`; nat 20 auto-hits and doubles damage dice; nat 1 auto-misses; `auto_hit` skips attack roll), heal (clamped to `max_hp`), or defend (adds temporary AC bonus until actor's next turn).
     - Clamps HP to `[0, max_hp]`, marks defeated combatants (`hp == 0`), updates victory/defeat outcome (`ongoing`, `victory`, `defeat`), advances to the next living combatant's turn (clearing their expired defend bonus), and appends rich `CombatEvent` entries (including roll details and human-readable message).
   - `choose_enemy_action(state: CombatState, data: GameData, rng: random.Random) -> tuple[str, str]`: simple deterministic AI selecting a valid action and living target for the active enemy.
4. Write thorough `pytest` unit tests following Red-Green-Refactor:
   - `tests/test_loader.py` (validates real `data/` files + tests error handling on broken schemas and invalid cross-references using `tmp_path`).
   - `tests/test_combat.py` (initiative order, hit/miss/nat 20 crit/nat 1 miss, healing clamp, defend AC bonus expiry, enemy AI, full fight to victory and to defeat, zero `pygame` imports).

## Acceptance Criteria

- `python -m pytest` passes all tests in `test_dice.py`, `test_rules.py`, `test_loader.py`, and `test_combat.py`.
- All 5 starter enemies (including `giant_rat`), 4 races, and 4 classes load cleanly from `data/*.json`.
- Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.

## Verification Log

- **Verification Status:** `Automated (pytest)` — Passed
- **TDD Process:** Followed Red-Green-Refactor (`tests/test_loader.py` and `tests/test_combat.py` written first and confirmed failing on missing modules; implemented `data/*.json`, `src/dnd2d/data_loader/`, and `src/dnd2d/core/combat.py`; refined edge-case tests).
- **Command Run:** `python -m pytest`
- **Result:** `80 passed in 0.47s` (`tests/test_combat.py`: 16 passed, `tests/test_dice.py`: 23 passed, `tests/test_loader.py`: 11 passed, `tests/test_rules.py`: 30 passed).
- **Invariants Verified:**
  - All 4 starter races (`human`, `elf`, `dwarf`, `halfling`), 4 classes (`fighter`, `wizard`, `rogue`, `cleric`), 17 actions, 5 enemies (`goblin`, `skeleton`, `orc`, `bandit`, `giant_rat`), and 3 encounter pools load and validate cleanly from `data/*.json`.
  - Schema validation and cross-reference error checks verified with `tmp_path` fixtures.
  - AST import checks confirm zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
  - `User Playtest Needed`: Not applicable to `task-002` (pure logic & data loader task; no Pygame UI changes).
