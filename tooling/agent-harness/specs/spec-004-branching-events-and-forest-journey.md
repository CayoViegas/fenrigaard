# Spec 004 — Data-Driven Branching Events Engine & Forest Journey to the Cavern Gate

- **Identifier:** `spec-004`
- **Title:** Data-Driven Branching Events Engine & Forest Journey to the Cavern Gate
- **Mode:** `full` — Introduces the pure-Python branching narrative & skill-check event engine (schema designed for the future Event Builder), story flags in `CampaignState`, a playable 3-event journey from the Tavern through the Whispering Forest to the Cavern Gate, atmospheric procedural scene backdrops (`assets/scenes/<art_id>.png` drop-in ready), and seamless Event ↔ Combat transitions.
- **Status:** `Draft`

---

## Summary

Deliver **Milestone 3**: build a reusable, JSON-driven **Branching Event & Skill-Check Engine** inspired by *Baldur's Gate 3* and *Fallout: New Vegas* (supporting attribute/DC rolls with party-member selection, class/race-unlocked dialogue options, Advantage grants, story flags, HP/healing consequences, and combat triggers), paired with a playable **3-stage journey from the Tavern through the Whispering Forest to the Cavern Gate** and atmospheric procedural `pygame-ce` scene backdrops.

---

## Outcome

- From the **Tavern Hub** (with a full `4/4` party), clicking **Embark on Journey** launches a 3-event branching journey: **Forest Edge Ambush → Overgrown Wayside Shrine → The Cavern Gate** (the threshold of Milestone 4's dungeon), while keeping a quick **Practice Skirmish** button available if desired.
- Each event presents an atmospheric illustrated banner (`art_id`), narrative text, speaker/context, and **multiple Fallout: New Vegas / BG3-style resolution choices**:
  - **Ability check choices** (`[STR/DEX/CON/INT/WIS/CHA — DC X]`): player picks **which of the 4 party members** attempts the roll (seeing each hero's modifier and Advantage highlighted), rolls the big **BG3-style animated d20** (`DiceShowcase`), and clicks **Continue** to enter the resulting branch (`critical_success`, `success`, `failure`, `critical_failure`).
  - **Class / Race-unlocked choices** (e.g., `[RANGER / DRUID]`, `[CLERIC / PALADIN]`, `[ROGUE]`): automatically unlocked when any living member of the active party matches the required class or race (granting unique peaceful/loot paths or Advantage on checks).
  - **Flag-gated choices**: decisions in earlier events (e.g., `spared_goblin_scout`, `shrine_blessing`) unlock special resolutions at later events (such as using a password to slip past the Cavern Gate guards without fighting!).
  - **Combat-triggering choices**: players can choose to fight (or trigger combat on a failed bluff/ambush), transitioning seamlessly into `CombatScene` with the specified `encounter_pool_id` and returning to the event's post-combat resolution node (`on_victory_node_id` / `on_defeat`).
- Completing the Cavern Gate event displays a Journey Summary (showing key story flags earned and party status) and returns cleanly to the Tavern.
- All event graph traversal, condition evaluation, check resolution, and side-effect application live in pure Python with zero `pygame` imports, validated by `loader.py` and `pytest` TDD — establishing the exact JSON schema that a future visual **Event Builder** will author.

---

## Acceptance Criteria

1. **Event Builder-Ready JSON Schema & Loader Validation (`data/events.json`, `pytest`)**
   - Define clean pure-Python dataclasses in `src/dnd2d/core/models.py` (or `src/dnd2d/core/events.py`):
     - `EventEffect`: optional `hp_delta_actor`, `hp_delta_party`, `set_flags`, `clear_flags`.
     - `EventOutcome`: `next_node_id` (or `None` to end the event), `outcome_text`, `effects: EventEffect`, optional `trigger_combat_pool_id`, optional `on_victory_node_id`.
     - `EventCheck`: `ability: Ability`, `dc: int`, optional `advantage_classes: tuple[str, ...]`, optional `advantage_races: tuple[str, ...]`, `success: EventOutcome`, `failure: EventOutcome`, optional `critical_success: EventOutcome`, optional `critical_failure: EventOutcome`.
     - `EventChoice`: `id`, `label`, `description`, optional `required_flags`, optional `forbidden_flags`, optional `required_classes`, optional `required_races`, and either `check: EventCheck` OR direct `outcome: EventOutcome`.
     - `EventNode`: `id`, `title`, `speaker` (optional), `art_id`, `text`, `choices: tuple[EventChoice, ...]`, `is_terminal: bool = False`.
     - `NarrativeEvent`: `id`, `title`, `entry_node_id`, `nodes: dict[str, EventNode]`.
   - `data/events.json` defines the 3-stage Forest Journey (`forest_crossroads`, `wayside_shrine`, `cavern_gate`) plus a journey sequence (`journey_order`) — each event offering at least 3 distinct resolution paths (ability checks, class/race options, flag payoffs, and combat).
   - `src/dnd2d/data_loader/loader.py` loads and validates `data/events.json` (validating unique event/node/choice IDs, valid `entry_node_id`, valid `next_node_id` / `on_victory_node_id`, valid `ability` names, valid `trigger_combat_pool_id` in `encounters.json`, valid `required_classes` / `required_races`, and `dc >= 1`).
2. **Pure-Python Branching Event Engine & Story Flags (`src/dnd2d/core/events.py`, `src/dnd2d/core/party.py`, `pytest`)**
   - Add `story_flags: set[str]` to `CampaignState` (persisting across events and returning to Tavern).
   - Pure-Python `EventRunner` / functions (zero `pygame` imports, deterministic with injectable `random.Random`):
     - `get_available_choices(node, campaign) -> list[ChoiceAvailability]` evaluating `required_flags`, `forbidden_flags`, `required_classes`, and `required_races` against the active party, returning clear lock/unlock metadata (so the UI can show `[ROGUE]` / `[FLAG]` tags cleanly).
     - `get_check_mode(check, actor) -> RollMode` granting `RollMode.ADVANTAGE` when the chosen party member's class/race matches `advantage_classes` / `advantage_races`.
     - `resolve_choice(event, node_id, choice_id, campaign, *, actor_id=None, rng=None) -> EventResolution`:
       - Runs `rules.skill_check()` when `choice.check` is present (respecting `critical_success` on nat 20 and `critical_failure` on nat 1 when defined, falling back to `success`/`failure`).
       - Applies `EventEffect` (`hp_delta_actor`, `hp_delta_party` clamped to `[1, max_hp]` or `[0, max_hp]` safely without silently soft-locking, `set_flags`, `clear_flags`).
       - Returns structured `EventResolution` containing `check_result: CheckResult | None`, `outcome: EventOutcome`, `applied_summary: list[str]`, and `combat_pool_id: str | None`.
3. **Atmospheric Procedural Scene Art Layer (`src/dnd2d/ui/scene_art.py`)**
   - `SceneArtProvider` checks `assets/scenes/<art_id>.png` first (via `pathlib.Path`), caching loaded images for seamless future drop-in art.
   - Falls back to rich, layered procedural `pygame-ce` atmospheric illustrations with subtle clamped-`dt` animations for:
     - `tavern_hearth` (warm timber tavern backdrop with flickering hearth glow — also enhances `TavernScene`!)
     - `forest_road` (moonlit/dusk pine silhouettes, mossy trail, overturned cart silhouette, drifting fireflies)
     - `forest_shrine` (ancient stone arch, glowing arcane runes, misty ravine)
     - `cavern_gate` (jagged dark stone cavern mouth, iron portcullis bars, flickering twin torches)
     - Deterministic fallback backdrop for any future unknown `art_id`.
4. **Playable `EventScene` with Party-Member Picker & BG3-Style Skill-Check Dice (`src/dnd2d/ui/event_scene.py`, `app.py`)**
   - Displays the atmospheric scene art banner (`art_id`), event progress indicator (`Stage 1/3 — Forest Edge`), speaker/title, readable narrative text, and active party mini-strip (HP bars + click-to-select roller!).
   - Clicking a direct choice applies its outcome immediately; clicking an ability-check choice rolls the **BG3-style animated d20** (reusing/extending `DiceShowcase` with explicit **`Continue [Space]`** confirmation, showing `d20 [X] + mod = total vs DC Y`, Advantage badge if active, and `SUCCESS!` / `CRITICAL SUCCESS!` / `FAILURE!` / `CRITICAL FAILURE!`).
   - When an outcome triggers combat (`trigger_combat_pool_id`), `GameApp` seamlessly launches `CombatScene` with that encounter pool; on **Victory**, returns to the event's `on_victory_node_id` (carrying post-combat HP!) so the story continues; on **Defeat**, returns safely to the Tavern (stabilizing fallen heroes at `1 HP`).
   - Completing all 3 forest stages shows the **Cavern Gate Reached** journey completion screen (listing story flags earned) and returns to the Tavern.
   - Headless smoke tests (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`) verify `SceneArtProvider`, `EventScene` (direct choice, ability check with d20 showcase + Continue, class/flag choices, combat trigger + post-combat return), and full `GameApp` journey flow.

---

## Proposed Plan

- **`task-006` — Event Builder JSON Schema, Loader Validation, Forest Journey Data & Pure-Python Event Engine (`pytest` TDD):**
  - Add event dataclasses (`EventEffect`, `EventOutcome`, `EventCheck`, `EventChoice`, `EventNode`, `NarrativeEvent`) to `src/dnd2d/core/models.py` and `events` + `journey_order` to `GameData`.
  - Add `story_flags: set[str]` to `CampaignState` in `src/dnd2d/core/party.py`.
  - Create `data/events.json` with the 3-stage Whispering Forest journey (`forest_crossroads`, `wayside_shrine`, `cavern_gate`) featuring rich Fallout: New Vegas / BG3-style multi-path resolutions.
  - Update `src/dnd2d/data_loader/loader.py` to load and strictly validate `data/events.json` (including cross-references to `encounters.json`, `classes.json`, and `races.json`).
  - Create `src/dnd2d/core/events.py` (`get_available_choices`, `get_check_mode`, `resolve_choice`, `JourneyState`).
  - Write comprehensive `pytest` TDD tests in `tests/test_events.py` and update `tests/test_loader.py` + `tests/test_party.py`.
- **`task-007` — Atmospheric Procedural Scene Art, `EventScene` UI & Journey Flow (`pygame-ce` Smoke + Playtest):**
  - Create `src/dnd2d/ui/scene_art.py` (`SceneArtProvider` with disk PNG lookup + animated procedural backdrops for `tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`).
  - Extend `src/dnd2d/ui/dice_showcase.py` (add `start_skill_check(check_result, ...)` so `EventScene` reuses the exact same BG3-style animated d20 + explicit **Continue [Space]**!).
  - Create `src/dnd2d/ui/event_scene.py` (`EventScene` with atmospheric banner, narrative panel, clickable party-member roller strip showing modifiers/Advantage, choice buttons with `[ABILITY DC]` / `[CLASS]` / `[FLAG]` tags, and BG3 dice showcase).
  - Update `src/dnd2d/ui/tavern_scene.py` (subtle `tavern_hearth` atmospheric header/backdrop + **Embark on Forest Journey** button alongside **Quick Skirmish**), `src/dnd2d/ui/combat_scene.py` (optional `encounter_pool_id` and custom return button label e.g. **Continue Journey** when launched from an event), and `src/dnd2d/ui/app.py` (orchestrating `CharCreationScene → TavernScene ↔ EventScene ↔ CombatScene`).
  - Expand `tests/test_smoke_ui.py` with headless smoke tests for `SceneArtProvider`, `EventScene`, and Event ↔ Combat transitions.
- **Verification strategy:**
  - `pytest` TDD for all event schema validation, flag gating, class/race unlocks, Advantage, critical outcomes, HP effects, and journey progression.
  - Headless `SDL_VIDEODRIVER=dummy` smoke tests for `SceneArtProvider`, `EventScene`, and `GameApp` journey transitions.
  - Manual Playtest Checklist for playing the Tavern → Forest → Cavern Gate journey across multiple resolution paths.

---

## Data & Extensibility Impact

- Establishes `data/events.json` as the canonical graph schema for both Milestone 4's full dungeon events and the future visual **Event Builder** tool.
- Establishes `assets/scenes/<art_id>.png` lookup in `SceneArtProvider` alongside `assets/sprites/<sprite_id>.png` in `AssetProvider`, so real illustrations can replace procedural backdrops at any time without code changes.

---

## Assumptions

- **Journey Scope (confirmed):** 3 connected narrative events from the Tavern through the Whispering Forest to the Cavern Gate (`forest_crossroads` → `wayside_shrine` → `cavern_gate`), setting up Milestone 4's dungeon delve inside the cavern.
- **Art (confirmed):** Procedural atmospheric `pygame-ce` backdrops via `SceneArtProvider` (with `assets/scenes/<art_id>.png` drop-in support for future real artwork).
- **Party HP on Traps:** Non-combat trap damage in events clamps at `1 HP` minimum (leaving characters battered rather than randomly killing a hero outside combat before the dungeon), while combat retains normal `0 HP` defeat rules.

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

None — all decisions for `spec-004` are clear and aligned with the roadmap. Ready for explicit user approval (`Draft → Approved`).
