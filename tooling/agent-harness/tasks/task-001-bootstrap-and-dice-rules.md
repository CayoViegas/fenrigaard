# Task 001 — Project Bootstrap, D&D 5e Dice, Rules & Core Models

- **Identifier:** `task-001`
- **Parent Spec:** `tooling/agent-harness/specs/spec-001-core-foundation-and-dice-combat.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

## Scope

1. Bootstrap project configuration:
   - `pyproject.toml` (Python `>=3.11`, runtime dependency `pygame-ce`, optional dev dependency `pytest`, `src/` package layout with `dnd2d`, `pytest` pythonpath configured to `src` so `python -m pytest` works out of the box without editable install if needed).
   - `.gitignore` (Python caches, `.pytest_cache/`, `.venv/`, build artifacts, IDE noise).
   - Package init files: `src/dnd2d/__init__.py`, `src/dnd2d/core/__init__.py`.
2. Implement `src/dnd2d/core/dice.py`:
   - `RollMode` enum (`NORMAL`, `ADVANTAGE`, `DISADVANTAGE`).
   - `RollResult` dataclass containing: `expression`, `rolls` (tuple of rolled dice), `kept_rolls` (tuple of dice kept, e.g. for adv/disadv), `modifier`, `total`, `mode`, `is_critical_hit` (True when d20 kept die == 20), `is_critical_miss` (True when d20 kept die == 1).
   - `parse_dice(expression: str) -> tuple[int, int, int]` supporting `NdS`, `NdS+M`, `NdS-M`, whitespace-tolerant, raising `ValueError` on invalid expressions (e.g., `0d6`, `2d0`, bad format).
   - `roll(expression: str, rng: random.Random | None = None, mode: RollMode = RollMode.NORMAL) -> RollResult`:
     - Supports `ADVANTAGE` / `DISADVANTAGE` on `1d20` rolls (rolls two d20s, keeps highest/lowest).
     - Deterministic when `rng` is injected.
   - `roll_damage(expression: str, rng: random.Random | None = None, critical: bool = False) -> RollResult`:
     - On `critical=True`, doubles the number of damage dice rolled (D&D 5e rule), keeping the flat modifier unchanged, and clamps minimum damage to 0 if negative modifier exceeds roll (or keep raw total >= 0 in damage helper).
3. Implement `src/dnd2d/core/rules.py`:
   - `Ability` enum (`STR`, `DEX`, `CON`, `INT`, `WIS`, `CHA`).
   - `AbilityScores` dataclass holding integer scores for all 6 abilities with `modifier(ability: Ability) -> int` using `math.floor((score - 10) / 2)`.
   - `proficiency_bonus(level: int) -> int` following D&D 5e (`2 + (level - 1) // 4`, raising `ValueError` for `level < 1`).
   - `CheckResult` dataclass (`ability`, `dc`, `roll_result`, `modifier`, `proficiency`, `total`, `success`, `is_critical_success`, `is_critical_failure`).
   - `skill_check(scores: AbilityScores, ability: Ability, dc: int, *, proficient: bool = False, level: int = 1, bonus: int = 0, mode: RollMode = RollMode.NORMAL, rng: random.Random | None = None) -> CheckResult` — generic check reusable by combat and future narrative events.
4. Implement `src/dnd2d/core/models.py`:
   - Pure Python dataclasses (`Race`, `CharacterClass`, `ActionType` enum, `TargetSide` enum, `Action`, `EnemyTemplate`, `EncounterEntry`, `EncounterPool`, `Combatant`, `CombatEvent`, `CombatState`, `GameData`).
   - Include `sprite_id: str` on `CharacterClass` (or `Combatant`) and `EnemyTemplate` so UI assets resolve cleanly by ID.
   - Zero `pygame` imports anywhere in `src/dnd2d/core/`.
5. Write thorough `pytest` unit tests following Red-Green-Refactor:
   - `tests/test_dice.py`
   - `tests/test_rules.py`
   - Include a test verifying `src/dnd2d/core/` modules do not import `pygame`.

## Acceptance Criteria

- `python -m pytest tests/test_dice.py tests/test_rules.py` passes cleanly.
- All dice expressions, advantage/disadvantage, nat 20/nat 1, critical damage doubling, ability modifiers, proficiency scaling, and `skill_check()` behave deterministically with seeded `random.Random`.
- All files, code, comments, and tests are in English.

## Verification Log

- **Automated (`pytest`):** Executed `python -m pytest tests/test_dice.py tests/test_rules.py -v` on Python 3.14.4 / pytest 9.2.0 — **53 passed in 0.34s** (after confirming Red phase failed with `ModuleNotFoundError: No module named 'dnd2d.core.dice'`).
- **Pygame Isolation:** Verified via AST inspection test `test_core_modules_do_not_import_pygame` that zero modules under `src/dnd2d/core/` import `pygame`.
- **Headless Smoke / User Playtest Needed:** Not applicable for `task-001` (pure-Python logic and project bootstrap only).
- **Files Created:**
  - `pyproject.toml`
  - `.gitignore`
  - `src/dnd2d/__init__.py`
  - `src/dnd2d/core/__init__.py`
  - `src/dnd2d/core/dice.py`
  - `src/dnd2d/core/rules.py`
  - `src/dnd2d/core/models.py`
  - `tests/test_dice.py`
  - `tests/test_rules.py`
