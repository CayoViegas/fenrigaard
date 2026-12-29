# Completion Report — Spec 004: Data-Driven Branching Events Engine, In-Combat Surrender & Tavern-to-Cavern Journey

- **Spec:** `tooling/agent-harness/specs/spec-004-branching-events-and-forest-journey.md`
- **Mode:** `full`
- **Status:** `Complete`
- **Date:** 2026-12-25

---

## Delivered Artifacts & Code

### Data-Driven Registries (`data/`)
- `data/events.json` — Event Builder-ready 4-stage journey (`tavern_rumors` → `forest_crossroads` → `wayside_shrine` → `cavern_gate`) featuring *Baldur's Gate 3* / *Fallout: New Vegas*-style ability checks, Advantage flags/classes, class/race dialogue unlocks, story flag payoffs, trap damage clamped at `1 HP`, combat triggers, and post-battle surrender interrogation (`on_surrender_node_id`).
- `data/encounters.json` — Added `"surrender_enemy_id": "goblin"` on `goblin_ambush`.

### Pure-Python Core & Data Loader (Zero `pygame` Imports)
- `src/dnd2d/core/models.py` — Event Builder-ready dataclasses (`EventEffect`, `EventOutcome`, `EventCheck`, `EventChoice`, `EventNode`, `NarrativeEvent`), `EncounterPool.surrender_enemy_id`, `CombatState.surrender_enemy_id` / `surrendered_enemy_id`, and `GameData.events` / `journey_order`.
- `src/dnd2d/core/party.py` — Added `story_flags: set[str]` to `CampaignState`.
- `src/dnd2d/core/combat.py` — Last-standing enemy surrender mechanic (designated enemy clamps at `1 HP` instead of `0 HP` when defeated last, emits `enemy_surrender` + `combat_end`, and ends combat in `CombatOutcome.VICTORY`; normal `0 HP` death when other enemies remain alive).
- `src/dnd2d/core/events.py` — Pure-Python branching event engine (`ChoiceAvailability`, `EventResolution`, `get_available_choices`, `get_check_mode`, `resolve_choice` with strict `1 HP` minimum trap clamp, and `JourneyState` with `on_surrender_node_id` / `on_victory_node_id` combat-return routing).
- `src/dnd2d/data_loader/loader.py` — Full schema & cross-reference validation for `data/events.json` and `EncounterPool.surrender_enemy_id`.

### Thin `pygame-ce` Presentation Layer (`src/dnd2d/ui/`)
- `src/dnd2d/ui/scene_art.py` — `SceneArtProvider` checking `assets/scenes/<art_id>.png` first (with caching) and rendering layered, clamped-`dt` animated procedural backdrops for `tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`, and unknown future IDs.
- `src/dnd2d/ui/dice_showcase.py` — Extended with `start_skill_check(...)` (BG3-style animated d20, Advantage badge, `d20 [X] + mod = total vs DC Y`, explicit **`Continue [Space]`**) and `enemy_surrender` (`SURRENDERED!`) callout support.
- `src/dnd2d/ui/event_scene.py` — Playable `EventScene` with stage header, story flag badges, animated atmospheric banner, narrative card + outcome feedback, clickable 4-hero party roller strip (live modifier & `ADV` preview), tagged choices (`[ABILITY DC]`, `[ADV]`, `[CLASS]`, `[FLAG]`, `[COMBAT]`) + `1`–`9` shortcuts, BG3 dice overlay, and **Cavern Gate Reached!** summary overlay.
- `src/dnd2d/ui/tavern_scene.py`, `src/dnd2d/ui/combat_scene.py`, `src/dnd2d/ui/app.py` — Subtle `tavern_hearth` backdrop + **Embark on Journey** / **Quick Skirmish** buttons in Tavern, `encounter_pool_id` / `SURRENDERED!` popup & badge / custom return button in Combat, and full `CharCreationScene → TavernScene ↔ EventScene ↔ CombatScene` routing.

### Automated Tests (`tests/`)
- `tests/test_events.py`
- Expanded `tests/test_combat.py`, `tests/test_loader.py`, `tests/test_party.py`, and `tests/test_smoke_ui.py` (10 headless `SDL_VIDEODRIVER=dummy` UI tests including `SceneArtProvider`, `EventScene`, surrender-to-interrogation routing, and journey completion).

---

## Harness Traceability & Independent Reviews

- **Plan:** `tooling/agent-harness/plans/plan-004-branching-events-and-forest-journey.md`
- **Tasks (all `Complete`):**
  - `tooling/agent-harness/tasks/task-006-events-engine-and-surrender-core.md`
  - `tooling/agent-harness/tasks/task-007-scene-art-event-ui-and-journey-flow.md`
- **Independent Task QA (all `Pass`):**
  - `tooling/agent-harness/qa/qa-task-006-events-engine-and-surrender-core.md`
  - `tooling/agent-harness/qa/qa-task-007-scene-art-event-ui-and-journey-flow.md`
- **Independent Spec Audit (`Pass`):**
  - `tooling/agent-harness/audits/audit-spec-004-branching-events-and-forest-journey.md`

---

## Verification Summary

| Check | Status | Evidence |
|---|---|---|
| Full unit, event, surrender & loader test suite (`python -m pytest`) | **Automated (`pytest`) — Verified** | **125 passed** (zero `pygame` imports in `core/` and `data_loader/`) |
| Headless `SceneArtProvider`, `EventScene`, surrender & journey smoke tests | **Headless Smoke — Verified** | 10 tests in `test_smoke_ui.py` passed under `SDL_VIDEODRIVER=dummy` / `SDL_AUDIODRIVER=dummy` |
| Live window atmosphere, dice feel, surrender & branching readability | **User Playtest Needed** | See Playtest Checklist below |

---

## Manual Playtest Checklist

1. Launch from the repository root in Windows PowerShell:
   ```powershell
   $env:PYTHONPATH="src"; python -m dnd2d
   ```
2. Create a hero, enter the **Tavern** (confirm subtle animated `tavern_hearth` backdrop), and recruit 3 companions (`4/4`) to unlock **Embark on Journey** and **Quick Skirmish**.
3. Click **Embark on Journey** and play **Stage 1 (`tavern_rumors`, inside the Tavern)**:
   - Hover skill-check choices and click different party members in the bottom strip to see live modifier & `ADV` updates.
   - Roll a check using the BG3-style d20 showcase and click **`Continue [Space]`** to earn intel flags (`knows_ambush_spot` or `knows_shrine_secret`).
4. Play **Stage 2 (`forest_crossroads`)**:
   - Try triggering `goblin_ambush` combat and defeating a **Goblin last** — confirm its HP stops at **`1`**, gold **`SURRENDERED!`** popup/badge fires, the Victory banner says `"An enemy surrendered! Continue to question them."`, and clicking **Continue Journey** enters the **A Surrendered Captive** interrogation dialogue!
5. Play **Stage 3 (`wayside_shrine`)** (notice `knows_shrine_secret` / `[ROGUE]` Advantage, `[CLERIC/PALADIN]` blessing, or non-combat trap clamping at `1 HP`) and **Stage 4 (`cavern_gate`)** (notice peaceful watchword option unlocked by `spared_goblin_scout` or `captured_goblin_intel`!).
6. Verify the **Cavern Gate Reached!** summary overlay lists your earned story flags and returns cleanly to the Tavern.
