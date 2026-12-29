# Task 007 — Atmospheric Procedural Scene Art, `EventScene` UI, Surrender Feedback & Journey Flow

- **Identifier:** `task-007`
- **Parent Spec:** `tooling/agent-harness/specs/spec-004-branching-events-and-forest-journey.md`
- **Depends On:** `task-006`
- **Status:** `Complete`
- **Verification Type:** Pygame Presentation (Headless Smoke Test + Manual Playtest Checklist)

## Scope

1. Create `src/dnd2d/ui/scene_art.py`:
   - `SceneArtProvider(assets_dir: Path)`:
     - Checks `assets_dir / "scenes" / f"{art_id}.png"` first (caching scaled `pygame.Surface` when present for future real art drop-in).
     - Otherwise renders rich, layered procedural `pygame-ce` atmospheric banners with subtle clamped-`dt` animations (`elapsed: float`) onto a target `rect`:
       - `tavern_hearth`: warm wood timber silhouettes, hearth stone arch, flickering amber fire glow & rising embers.
       - `forest_road`: dusk/moonlit sky gradient, layered pine silhouettes, winding mossy trail, overturned cart silhouette, drifting fireflies.
       - `forest_shrine`: misty ravine, ancient moss-draped stone arch, softly pulsing cyan arcane runes.
       - `cavern_gate`: jagged dark stone cavern mouth, iron portcullis bars, twin flickering wall torches.
       - Deterministic atmospheric fallback for any future unknown `art_id`.
2. Update `src/dnd2d/ui/dice_showcase.py`:
   - Add `start_skill_check(check_result: CheckResult, *, actor_name: str, choice_label: str, mode: RollMode, outcome_title: str, outcome_detail: str) -> None` so `EventScene` reuses the exact same BG3-style animated d20 + formula (`d20 [X] + mod = total vs DC Y`, Advantage badge when applicable) + explicit **`Continue [Space]`** button!
   - Also recognize `enemy_surrender` events in `DiceShowcase.start(...)` (showing a clear `SURRENDERED!` callout on the result card).
3. Create `src/dnd2d/ui/event_scene.py` (`EventScene`):
   - Thin `pygame-ce` scene backed by `JourneyState`, `CampaignState`, `dnd2d.core.events`, `SceneArtProvider`, `AssetProvider`, and `DiceShowcase`.
   - Displays at `1280x720`:
     - Top bar: Stage indicator (`Stage X/4 — <Event Title>`), current `story_flags` count/badges, **Return to Tavern** escape button (optional/clean).
     - Upper atmospheric illustrated banner rendered by `SceneArtProvider` (`art_id`, animated with clamped `dt`).
     - Left/center narrative card: Speaker tag (if any), node title, wrapped readable narrative text, and **last outcome feedback banner** when an effect occurred (e.g., `Flag gained: knows_ambush_spot`, `-3 HP`, `+4 HP`).
     - Party roller strip (bottom-left or side): all 4 active party members with sprite, HP bar, and click-to-select roller (automatically showing each hero's modifier for the hovered/active check ability and an `ADV` badge if they get Advantage!).
     - Choice buttons list: shows all available choices with clear tags (`[CHA DC 12]`, `[ADV]`, `[ROGUE]`, `[FLAG]`, `[COMBAT]`) plus keyboard shortcuts `1`–`9`.
     - When a choice has a `check`, triggers `DiceShowcase.start_skill_check(...)` (holding indefinitely on the result until **`Continue [Space]`** is clicked, then transitioning to the outcome node or triggering combat!).
     - When `JourneyState.is_complete` is True (after completing Stage 4 `cavern_gate`), renders a crisp **Cavern Gate Reached!** Journey Summary overlay showing earned story flags and a **Return to Tavern** button.
4. Update `src/dnd2d/ui/tavern_scene.py`, `src/dnd2d/ui/combat_scene.py`, and `src/dnd2d/ui/app.py`:
   - `TavernScene`: render a subtle `tavern_hearth` atmospheric banner/backdrop via `SceneArtProvider`, and offer **Embark on Journey** (primary button, gated on `4/4` full party) plus **Quick Skirmish** (secondary button, gated on `4/4`)!
   - `CombatScene`: accept optional `encounter_pool_id: str | None = None`, `return_button_label: str = "Return to Tavern"`, and handle `enemy_surrender` events with a gold/amber `SURRENDERED!` floating popup and clear Victory banner subtitle (`An enemy surrendered! Continue to question them.`).
   - `GameApp`: wire `SceneArtProvider` and full routing `CharCreationScene → TavernScene ↔ EventScene ↔ CombatScene`:
     - When `EventScene` triggers combat (`combat_pool_id`), launch `CombatScene` with `encounter_pool_id=combat_pool_id` and `return_button_label="Continue Journey"`.
     - On Combat return: call `campaign.apply_combat_results(combat_state)`. If `VICTORY`, advance `JourneyState.resolve_combat_return(combat_state, data)` (routing to `on_surrender_node_id` if `combat_state.surrendered_enemy_id` is set, else `on_victory_node_id`) and return to `EventScene`! If `DEFEAT`, return safely to `TavernScene`.
5. Update `tests/test_smoke_ui.py`:
   - Test `SceneArtProvider` renders all 4 scene art IDs (`tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`) plus disk PNG loading when present.
   - Test `EventScene` end-to-end under `SDL_VIDEODRIVER=dummy`: direct choice, skill-check choice with `DiceShowcase` rolling → explicit Continue → branch transition, combat trigger + post-combat surrender return into interrogation node, and Journey completion returning to Tavern.
   - Record a concrete manual **Playtest Checklist** in the Verification Log.

## Acceptance Criteria

- `python -m pytest -v` passes all tests including the new headless UI smoke tests.
- Core engine and data loader remain 100% free of `pygame` imports.
- All code, UI text, tests, and task updates are in English.

## Verification Log

### Implemented Files
- Created `src/dnd2d/ui/scene_art.py` (`SceneArtProvider` with `assets/scenes/<art_id>.png` lookup + caching and layered animated procedural `pygame-ce` backdrops for `tavern_hearth`, `forest_road`, `forest_shrine`, `cavern_gate`, and deterministic fallback for unknown IDs).
- Updated `src/dnd2d/ui/dice_showcase.py` (added `start_skill_check(...)` with Advantage badge, `d20 [X] + mod = total vs DC Y`, `SUCCESS!`/`CRITICAL SUCCESS!`/`FAILURE!`/`CRITICAL FAILURE!` verdicts, and `Continue [Space]`; added `enemy_surrender` `SURRENDERED!` callout in `start(...)`).
- Created `src/dnd2d/ui/event_scene.py` (`EventScene` with stage header, animated scene art banner, narrative & outcome feedback card, clickable party-member roller strip with dynamic ability modifier and `ADV` preview, tagged choice buttons with `1`-`9` shortcuts, BG3 d20 overlay, and **Cavern Gate Reached!** journey summary).
- Updated `src/dnd2d/ui/tavern_scene.py` (subtle animated `tavern_hearth` backdrop + **Embark on Journey** primary button and **Quick Skirmish** secondary button, both gated on `4/4` full party).
- Updated `src/dnd2d/ui/combat_scene.py` (optional `encounter_pool_id` passing `pool.surrender_enemy_id` into `start_combat`, customizable `return_button_label`, gold `SURRENDERED!` floating popup, `SURRENDERED` combatant badge, and surrender Victory banner subtitle).
- Updated `src/dnd2d/ui/app.py` (wired `SceneArtProvider` and full `CharCreationScene -> TavernScene <-> EventScene <-> CombatScene` routing, honoring `on_surrender_node_id` vs `on_victory_node_id` on Victory and returning safely to `TavernScene` on Defeat).
- Expanded `tests/test_smoke_ui.py` with headless smoke tests for `SceneArtProvider`, `EventScene` (roller selection, skill check + BG3 dice + Continue, combat trigger, surrender routing into `crossroads_surrender`, flag-unlocked Stage 4 password, and Journey completion), and `GameApp` routing.

### Automated Verification
- **Automated (`pytest`)**: `python -m pytest -v` → **125 passed in 1.92s** (0 failures, 0 warnings).
- **Headless Smoke (`SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`)**: all 10 tests in `tests/test_smoke_ui.py` passed, including `test_scene_art_provider_renders_all_scenes_fallback_and_disk_png`, `test_event_scene_direct_choice_skill_check_surrender_routing_and_journey_completion`, `test_game_app_journey_and_tavern_routing_smoke`, `test_game_app_headless_loop_smoke`, and `test_core_and_data_loader_have_zero_pygame_imports` (zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`).
- **User Playtest Needed**: Visual polish, animation pacing, typography/wrapping, and interactive feel across the 4-stage journey require live window verification using the Playtest Checklist below.

### Manual Playtest Checklist (User Playtest Needed)
1. **Launch (Windows PowerShell):**
   ```powershell
   python -m dnd2d
   ```
2. **Tavern Backdrop & Party Gating:**
   - Create a hero and enter **The Hearthstone Tavern**.
   - Confirm a subtle, flickering warm hearth backdrop (`tavern_hearth`) renders cleanly behind the Tavern Hub without hurting card legibility.
   - Confirm both **Embark on Journey** and **Quick Skirmish** are disabled until 3 companions are recruited (`4/4`).
   - Optionally click **Quick Skirmish** to verify a standard skirmish still shows **Return to Tavern** on completion.
3. **Stage 1 — Hearthside Rumors (`tavern_rumors`):**
   - Click **Embark on Journey**. Verify the top bar shows `Stage 1/4 — Hearthside Rumors` and the animated `tavern_hearth` banner renders with rising embers.
   - Hover a skill-check choice (e.g., `[CHA DC 12]`) and click different heroes in the bottom party roller strip; confirm each hero's modifier and `ADV` badge update clearly.
   - Trigger a skill check: confirm the BG3-style d20 rolls, displays `d20 [X] + mod = total vs DC Y` with `SUCCESS!`/`FAILURE!` (and `[ADVANTAGE]` if active), and waits until you click **Continue [Space]** or press `Space`.
   - Advance past the terminal node (`Continue Journey [Space]`) into Stage 2.
4. **Stage 2 — Forest Crossroads Ambush (`forest_crossroads`) & Last-Standing Surrender:**
   - Confirm the animated `forest_road` banner (moonlight, pines, overturned cart, drifting fireflies) renders cleanly.
   - Trigger combat (`charge_ambush` or a failed check) to enter the `goblin_ambush` encounter.
   - Leave a **Goblin** as the **last standing enemy** and reduce it to lethal damage: confirm its HP stops at **`1`**, a gold `SURRENDERED!` popup and `SURRENDERED` badge appear, the dice card shows `SURRENDERED!`, and the Victory banner reads `"An enemy surrendered! Continue to question them."` with a **Continue Journey** button.
   - Click **Continue Journey** and confirm you enter the **A Surrendered Captive** (`crossroads_surrender`) dialogue node! Spare or interrogate the goblin to earn the watchword flag.
5. **Stage 3 (`wayside_shrine`) & Stage 4 (`cavern_gate`) → Completion:**
   - Confirm the pulsing cyan runes on `forest_shrine` and twin flickering wall torches on `cavern_gate`.
   - At the Cavern Gate, verify the earned goblin watchword choice appears with a `[FLAG: ...]` tag (or test a check/assault).
   - Finish Stage 4 and confirm the **Cavern Gate Reached!** Journey Summary overlay lists your earned story flags and returns cleanly to **The Hearthstone Tavern** when clicking **Return to Tavern**.
