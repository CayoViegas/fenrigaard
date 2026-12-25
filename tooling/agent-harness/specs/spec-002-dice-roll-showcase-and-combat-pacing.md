# Spec 002 — BG3-Style Dice Roll Showcase, Combat Pacing & Readable Consequences

- **Identifier:** `spec-002`
- **Title:** BG3-Style Dice Roll Showcase, Combat Pacing & Readable Consequences
- **Mode:** `lite` — Focused UI/UX polish inside `src/dnd2d/ui/` (2–3 files) using existing `CombatEvent` and `RollResult` data, with zero changes to `core/` rules or JSON schemas.
- **Status:** `Complete` (Rev 2 explicitly approved and completed on 2026-12-24)

---

## Summary

Improve combat readability and tabletop feel in `CombatScene` by slowing down turn cadence to a deliberate, easy-to-follow pace, adding a prominent center-screen **Baldur's Gate 3-inspired dice roll showcase** (animated polyhedral die + modifier breakdown + clear Hit/Crit/Miss/Heal/Defend verdict), adding **floating consequence callouts** over target cards, and making the **Dice & Combat Log** larger and easier to read.

---

## Outcome

- Every attack, heal, and defend action (both player and enemy) is visually easy to follow without squinting at the combat log:
  - A large animated die appears in the center arena, briefly rolls, locks onto the true rolled face from `RollResult`, shows the modifier math (`die + mod = total vs AC`), and clearly displays the outcome (`HIT!`, `CRITICAL HIT!`, `MISS!`, `AUTO-HIT!`, `HEALED!`, `DEFENDING!`).
  - Target cards display bold floating consequence callouts (`-9 DMG`, `CRIT -15!`, `MISS`, `+7 HP`, `+3 AC`, `DEFEATED!`) that drift upward and fade smoothly.
  - Combat pacing is unhurried: enemy turns wait until the current dice showcase finishes plus a short breathing pause, while clicking or pressing `Space`/`Enter` lets the player skip/advance an active showcase animation at any time.
  - The bottom-right **Dice & Combat Log** uses larger, cleaner typography and supports mouse-wheel scrolling to inspect earlier rounds.

---

## Acceptance Criteria

1. **Prominent Dice Roll Showcase (BG3-Style Center Stage)**
   - Whenever any combat action executes (player or enemy), the center panel displays a dedicated dice showcase driven directly by the real `CombatEvent` and its `RollResult` fields (`attack_roll`, `damage_roll`, `heal_roll`).
   - Renders a large geometric polyhedral die (d20 polygon for attack rolls, distinct polygon for damage/heal dice) that animates briefly before settling on the actual rolled number.
   - Displays clear formula math (e.g., `d20 [14] + 5 = 19  vs  AC 15`) and a prominent verdict badge (`HIT!`, `CRITICAL HIT!` for nat 20, `CRITICAL MISS!` for nat 1, `MISS`, `AUTO-HIT`, `HEAL`, `DEFEND`), plus the resulting damage/heal/AC consequence and `DEFEATED!` indicator when applicable.
2. **Visible Consequences on Target Cards**
   - Affected target cards spawn bold floating consequence text (`-9`, `CRIT -15!`, `MISS`, `+7 HP`, `+3 AC`, `DEFEATED!`) that rises and fades smoothly using clamped `dt`.
   - Active attacker and target cards remain visually highlighted during the roll showcase so it is immediately obvious who acted on whom.
3. **Explicit "Continue" Confirmation & Slower Combat Pacing (BG3-Style)**
   - The dice showcase uses a two-step flow:
     1. **Rolling phase (`~0.85s`):** The die tumbles at a readable pace and settles onto the real rolled face. Clicking or pressing `Space`/`Enter` during the rolling phase skips straight to the settled **Result** phase (never dismissing the result unread).
     2. **Result phase (held indefinitely until player confirms):** Once settled, the showcase displays the math, verdict, consequence, and a prominent clickable **`Continue  [Space]`** button. Combat does **not** advance to the next turn (player or enemy) until the player explicitly clicks **Continue** (or presses `Space`/`Enter`).
   - Enemy turns include a slower pre-action beat (`~1.0s`) after the previous showcase is dismissed, clearly announcing which enemy is about to act before its die starts rolling.
   - Floating consequence popups remain visible longer (`~2.0s`) so the player always sees who took damage/healing/defeat alongside the center roll result.
4. **Larger, Scrollable Dice & Combat Log**
   - Increase combat log font size and line spacing so log entries are comfortably readable at `1280x720`.
   - Support mouse-wheel scrolling over the log panel (auto-scrolling back to newest on new events).
5. **Architecture & Verification**
   - Zero changes to `src/dnd2d/core/` or `src/dnd2d/data_loader/` (pure-logic isolation remains intact).
   - Existing `python -m pytest` suite stays green, and `tests/test_smoke_ui.py` covers the new dice showcase animation, floating popups, skip-on-input behavior, and full turn pacing under `SDL_VIDEODRIVER=dummy`.

---

## Proposed Plan

- **Update `src/dnd2d/ui/dice_showcase.py`:**
  - Change `DiceShowcase` from auto-dismiss to **explicit Continue** (`require_continue: bool = True` by default):
    - Increase default `roll_duration` from `0.55s` to `0.85s` with a slightly slower, more readable die tumble rate.
    - When `elapsed >= roll_duration`, settle into the **Result** phase and hold indefinitely until `advance()` is called.
    - Calling `advance()` during the `rolling` phase snaps straight to the `result` phase (`elapsed = roll_duration`); calling `advance()` during the `result` phase dismisses the showcase so the next turn proceeds.
    - Render a prominent clickable **`Continue  [Space]`** button at the bottom of the showcase panel during the `result` phase (exposing `continue_button_rect` for hit-testing and hover state).
  - Increase `FloatingPopup` default duration from `1.25s` to `2.0s`.
- **Update `src/dnd2d/ui/combat_scene.py`:**
  - Increase default `enemy_turn_delay` from `0.65s` to `1.0s` so enemies clearly announce their turn before rolling.
  - Route `Space`/`Enter` and left-clicks during an active showcase through `dice_showcase.advance()` (during rolling -> snap to result; during result -> require clicking the **Continue** button or pressing `Space`/`Enter` to advance).
  - Keep action panel hint updated (`Click Continue or press Space/Enter to proceed`).
- **Update `tests/test_smoke_ui.py`:**
  - Verify the showcase stays held indefinitely in the `result` phase across repeated `update(0.1)` calls until explicitly advanced.
  - Verify clicking/pressing `Space` during `rolling` snaps to `result` (does not dismiss), and clicking `continue_button_rect` or pressing `Space` in `result` dismisses the showcase and unlocks the next turn.
- **Verification strategy:**
  - `python -m pytest -v` (all tests including updated headless smoke tests).
  - Manual Playtest Checklist confirming multi-enemy turns (like 3+ Goblins acting first) are completely readable one roll at a time.

---

## Assumptions

- `CombatEvent` already contains all required `RollResult` data (`attack_roll`, `damage_roll`, `heal_roll`, `amount`, `event_type`), so no changes to `src/dnd2d/core/` are required.
- All dice shapes are rendered cleanly with `pygame-ce` vector polygons (no external image files needed, matching M1's placeholder-ready visual style).

---

## Constraints

- Keep `src/dnd2d/core/` and `src/dnd2d/data_loader/` untouched (zero `pygame` imports).
- All repository files, code, UI text, tests, and commit messages in **English**.
- No `git commit` or `git push` executed by the agent.

---

## Non-Goals

- 3D physics-simulated dice (2D stylized polyhedral die animation is clean, crisp, and fast in `pygame-ce`).
- Sound effects / dice rattle audio (deferred to a future audio polish spec).
- Character creation, Tavern hub, or narrative events (upcoming `spec-003+`).

---

## Delivery & Verification

### Files Created / Modified
- `src/dnd2d/ui/dice_showcase.py` (`DiceShowcase` with `0.85s` ease-out rolling tumble, indefinite Result hold, explicit clickable **`Continue [Space]`** button, two-step `advance()` so clicking/Space during rolling reveals the result without dismissing it unread, and `2.0s` `FloatingPopup` consequence callouts).
- `src/dnd2d/ui/combat_scene.py` (slower `1.0s` pre-action enemy turn beat, explicit Continue button + `Space`/`Enter` progression after every roll, attacker/target card highlighting, larger font `23` and `MOUSEWHEEL` scrolling for the Dice & Combat Log).
- `tests/test_smoke_ui.py` (verified indefinite hold in Result phase across repeated `update()` calls, click-during-rolling snapping to Result without dismissing, outside-click safety, and Continue button dismissal).

### Automated Verification
- **Automated (`pytest`) & Headless Smoke — Verified:** `python -m pytest -v` -> **86 passed in 1.05s** (zero `pygame` imports in `src/dnd2d/core/` and `src/dnd2d/data_loader/`).

### Manual Playtest Checklist (`User Playtest Needed`)
1. Launch from the project root in Windows PowerShell:
   ```powershell
   $env:PYTHONPATH="src"; python -m dnd2d
   ```
2. Start a fight (especially when multiple enemies win initiative) and confirm each enemy pauses ~1.0s announcing its turn, tumbles the d20 (~0.85s), and **stops indefinitely** on the Result screen until you click **Continue [Space]** or press `Space`/`Enter`.
3. Confirm clicking anywhere *outside* the **Continue** button during the Result phase does not accidentally dismiss the roll.
4. Confirm clicking or pressing `Space`/`Enter` *during* the rolling animation snaps cleanly to the Result phase (and does not skip reading the result).
5. Confirm floating consequence popups (`-X DMG`, `CRIT -X!`, `MISS`, `+X HP`, `+X AC`, `DEFEATED!`) stay visible long enough (`~2.0s`) to read clearly alongside the center roll.

