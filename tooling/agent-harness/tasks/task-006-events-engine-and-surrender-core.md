# Task 006 — Event Builder Schema, In-Combat Surrender Core, 4-Stage Journey Data & Pure-Python Events Engine

- **Identifier:** `task-006`
- **Parent Spec:** `tooling/agent-harness/specs/spec-004-branching-events-and-forest-journey.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD)

## Scope

1. Update `src/dnd2d/core/models.py`:
   - Add optional `surrender_enemy_id: str | None = None` on `EncounterPool`.
   - Add optional `surrender_enemy_id: str | None = None` and `surrendered_enemy_id: str | None = None` on `CombatState`.
   - Add pure-Python Event Builder-ready dataclasses:
     - `EventEffect(hp_delta_actor: int = 0, hp_delta_party: int = 0, set_flags: tuple[str, ...] = (), clear_flags: tuple[str, ...] = ())`
     - `EventOutcome(next_node_id: str | None, outcome_text: str, effects: EventEffect = EventEffect(), trigger_combat_pool_id: str | None = None, on_victory_node_id: str | None = None, on_surrender_node_id: str | None = None)`
     - `EventCheck(ability: Ability, dc: int, success: EventOutcome, failure: EventOutcome, critical_success: EventOutcome | None = None, critical_failure: EventOutcome | None = None, advantage_classes: tuple[str, ...] = (), advantage_races: tuple[str, ...] = (), advantage_flags: tuple[str, ...] = ())`
     - `EventChoice(id: str, label: str, description: str = "", required_flags: tuple[str, ...] = (), forbidden_flags: tuple[str, ...] = (), required_classes: tuple[str, ...] = (), required_races: tuple[str, ...] = (), check: EventCheck | None = None, outcome: EventOutcome | None = None)`
     - `EventNode(id: str, title: str, art_id: str, text: str, choices: tuple[EventChoice, ...] = (), speaker: str | None = None, is_terminal: bool = False)`
     - `NarrativeEvent(id: str, title: str, entry_node_id: str, nodes: dict[str, EventNode])`
   - Add `events: dict[str, NarrativeEvent] = field(default_factory=dict)` and `journey_order: tuple[str, ...] = ()` to `GameData` (keeping backwards compatibility with existing minimal `GameData` constructors).
2. Update `src/dnd2d/core/party.py`:
   - Add `story_flags: set[str] = field(default_factory=set)` to `CampaignState`.
3. Update `src/dnd2d/core/combat.py`:
   - Add optional `surrender_enemy_id: str | None = None` parameter to `start_combat(...)`, stored on `CombatState.surrender_enemy_id`.
   - In `perform_action(...)`: when an enemy with `template_id == state.surrender_enemy_id` would drop to `<= 0 HP` **and** all other enemies are already defeated (`not other.is_alive`), clamp `target.hp = 1`, set `state.surrendered_enemy_id = target.id`, set `state.outcome = CombatOutcome.VICTORY`, and emit an `enemy_surrender` `CombatEvent` (instead of `defeated`) plus `combat_end`!
   - If that enemy is defeated while another enemy is still alive, it dies normally (`0 HP`, `defeated`) and surrender does not trigger.
4. Update `data/encounters.json` and create `data/events.json`:
   - In `data/encounters.json`, add `"surrender_enemy_id": "goblin"` to `goblin_ambush`.
   - Create `data/events.json` with `"journey_order": ["tavern_rumors", "forest_crossroads", "wayside_shrine", "cavern_gate"]` and all 4 richly branching events:
     - `tavern_rumors` (`art_id: "tavern_hearth"`): inside the Tavern before departure; offers `[CHA DC 12]` merchant intel (`knows_ambush_spot`), `[INT DC 12]` map study (`knows_shrine_secret`), `[BARD / ROGUE]` class option (free intel + party fortification), or direct departure.
     - `forest_crossroads` (`art_id: "forest_road"`): overturned cart ambush; pays off `knows_ambush_spot` (Advantage on `[WIS DC 12]` scout check or sneak route), `[CHA DC 13]` parley (`spared_goblin_scout` + gate password), `[RANGER / DRUID]` class bypass, or combat (`goblin_ambush`) with **both** `on_victory_node_id` AND **`on_surrender_node_id`** (post-battle interrogation of the 1 HP Goblin: `[CHA/STR]` intimidate for password `captured_goblin_intel`, spare for `spared_goblin_scout`, or move on!).
     - `wayside_shrine` (`art_id: "forest_shrine"`): ancient rune shrine; `[INT DC 13]` decipher (Advantage if `knows_shrine_secret`; failure deals `-3 HP` trap zap clamped at `1 HP`), `[DEX DC 13]` disarm snare (Advantage for `rogue`), `[CLERIC / PALADIN]` class blessing (`+4 HP` party + `shrine_blessing`), or safe bypass.
     - `cavern_gate` (`art_id: "cavern_gate"`): dungeon threshold guarded by raiders; `[FLAG: spared_goblin_scout]` or `[FLAG: captured_goblin_intel]` peaceful password entry, `[STR DC 14]` force rusted side-grate, `[CHA DC 14]` bluff (fail triggers `raider_warband`), or direct assault (`raider_warband` -> victory node).
5. Update `src/dnd2d/data_loader/loader.py`:
   - Validate optional `surrender_enemy_id` on `EncounterPool` (must reference a valid enemy ID in `enemies.json`).
   - Load and validate `data/events.json` (if present — required in real `data/`, optional/empty fallback ONLY if not needed? Make it required in `load_game_data` and update minimal test fixture in `tests/test_loader.py` cleanly!): validate unique IDs, `journey_order` entries exist in `events`, `entry_node_id` exists in `nodes`, every `next_node_id`/`on_victory_node_id`/`on_surrender_node_id` exists in that event's `nodes`, every choice has exactly one of `check` or `outcome`, `dc >= 1`, valid `Ability`, valid `trigger_combat_pool_id` in `encounters`, valid `required_classes`/`advantage_classes` in `classes`, valid `required_races`/`advantage_races` in `races`.
6. Create `src/dnd2d/core/events.py` (pure Python, zero `pygame`):
   - `ChoiceAvailability` dataclass (`choice`, `available: bool`, `reason: str | None`, `unlocked_by_tag: str | None`).
   - `EventResolution` dataclass (`choice_id`, `actor_id`, `check_result: CheckResult | None`, `outcome: EventOutcome`, `applied_summary: tuple[str, ...]`, `combat_pool_id: str | None`, `next_node_id: str | None`).
   - `get_available_choices(node: EventNode, campaign: CampaignState) -> list[ChoiceAvailability]`
   - `get_check_mode(check: EventCheck, actor: Combatant, campaign: CampaignState) -> RollMode`
   - `resolve_choice(event: NarrativeEvent, node_id: str, choice_id: str, campaign: CampaignState, *, actor_id: str | None = None, rng: random.Random | None = None) -> EventResolution`:
     - Non-combat HP damage (`hp_delta_actor < 0` or `hp_delta_party < 0`) strictly clamps at **`1 HP`** minimum; healing clamps at `max_hp`.
   - `JourneyState` dataclass (`event_ids: tuple[str, ...]`, `stage_index: int = 0`, `current_node_id: str`, `pending_victory_node_id: str | None = None`, `pending_surrender_node_id: str | None = None`, `is_complete: bool = False`) + clean helper methods (`start_journey(data)`, `current_event(data)`, `current_node(data)`, `advance_to_node_or_next_stage(next_node_id, data)`, `resolve_combat_return(combat_state, data)`).
7. Write thorough `pytest` TDD unit tests:
   - `tests/test_events.py`
   - Expand `tests/test_combat.py` (last-standing surrender to `1 HP` + Victory vs. earlier kill to `0 HP` normal death).
   - Expand `tests/test_loader.py` (real `events.json` + invalid event cross-references & invalid `surrender_enemy_id`).

## Acceptance Criteria

- `python -m pytest -v` passes all existing and new tests cleanly.
- Zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- All files, code, JSON data, comments, and tests are in English.

## Verification Log

- **Automated (`pytest`):** Executed `python -m pytest -v` on Windows/Python 3.14.4 (`pytest 9.2.0`): **122 passed in 1.51s** (0 failed, 0 skipped).
  - Red-Green-Refactor TDD verified: initial Red run failed with `ModuleNotFoundError: No module named 'dnd2d.core.events'`; after implementation, all 122 tests pass including:
    - `tests/test_events.py` (choice availability for flags/classes/races, `get_check_mode` Advantage via class/race/flag, `resolve_choice` success/crit/fumble/effects & `1 HP` trap damage clamp, 4-stage real `JourneyState` progression, and surrender vs. normal victory combat return routing).
    - `tests/test_combat.py` (last-standing designated enemy surrender at `1 HP` + `enemy_surrender` + `CombatOutcome.VICTORY` for normal & auto-hit attacks, and normal `0 HP` death when another enemy is alive).
    - `tests/test_loader.py` (real `data/events.json` & `goblin_ambush.surrender_enemy_id`, plus negative tests for invalid `surrender_enemy_id`, `journey_order`, node references, choice `check`/`outcome` exclusivity, combat pool, class, and `dc < 1`).
    - `tests/test_party.py` (`CampaignState.story_flags` initialization and per-campaign isolation).
    - Zero-`pygame` AST boundary tests for `src/dnd2d/core/` and `src/dnd2d/data_loader/`.
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`):** Existing UI smoke suite (`tests/test_smoke_ui.py`) ran as part of `pytest` and passed with no regressions.
- **User Playtest Needed:** Not applicable for `task-006` (pure logic & data layer; UI playtesting belongs to `task-007`).
