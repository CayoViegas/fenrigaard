# Spec 002 — BG3-Style Dice Roll Showcase, Combat Pacing & Readable Consequences

- **Identifier:** `spec-002`
- **Title:** BG3-Style Dice Roll Showcase, Combat Pacing & Readable Consequences
- **Mode:** `lite` — Focused UI/UX polish inside `src/dnd2d/ui/` (2–3 files) using existing `CombatEvent` and `RollResult` data, with zero changes to `core/` rules or JSON schemas.
- **Status:** `Approved` (explicitly approved by user on 2026-12-24)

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
3. **Slower, Deliberate Combat Pacing (With Optional Skip)**
   - During an active roll showcase (~1.5s–1.8s total across roll tumble + result hold), next turns (both enemy AI and new player action inputs) pause cleanly so actions never pile up unreadably.
   - Enemy turns include a short pre-action beat (~0.55s) after the previous showcase finishes so each enemy action is easy to track.
   - Clicking anywhere or pressing `Space`/`Enter` during an active showcase immediately finishes/skips the remaining showcase timer so players can play faster whenever they want.
4. **Larger, Scrollable Dice & Combat Log**
   - Increase combat log font size and line spacing so log entries are comfortably readable at `1280x720`.
   - Support mouse-wheel scrolling over the log panel (auto-scrolling back to newest on new events).
5. **Architecture & Verification**
   - Zero changes to `src/dnd2d/core/` or `src/dnd2d/data_loader/` (pure-logic isolation remains intact).
   - Existing `python -m pytest` suite stays green, and `tests/test_smoke_ui.py` covers the new dice showcase animation, floating popups, skip-on-input behavior, and full turn pacing under `SDL_VIDEODRIVER=dummy`.

---

## Proposed Plan

- **New module `src/dnd2d/ui/dice_showcase.py`:**
  - `DiceShowcase` state + renderer: consumes a list of `CombatEvent`s from a single action, runs a short two-phase clamped-`dt` timeline (`rolling` tumble ~0.55s → `result` hold ~1.15s, skippable via `skip()`), and renders a large polyhedral d20/damage die, modifier math, verdict pill, and damage/heal breakdown in the center arena.
  - `FloatingPopup` dataclass + updater/renderer for target-card consequence callouts (`-9`, `CRIT -15!`, `MISS`, `+7 HP`, `+3 AC`, `DEFEATED!`).
- **Update `src/dnd2d/ui/combat_scene.py`:**
  - Integrate `DiceShowcase` and `FloatingPopup` list into `update(dt)`, `handle_event(event)`, and `render(surface)`.
  - Gate enemy turns and new player action execution while `DiceShowcase.is_active` is True (while allowing `Space`/`Enter`/left-click to skip the showcase immediately, and `R` to restart anytime).
  - Increase default `enemy_turn_delay` from `0.45s` to `0.65s` (after showcase completion) for comfortable pacing.
  - Highlight both the acting combatant and target during the showcase.
  - Increase combat log font size (`19` → `23`), widen log layout slightly if helpful, and add `MOUSEWHEEL` scroll offset support.
- **Update `tests/test_smoke_ui.py`:**
  - Add headless smoke tests verifying `DiceShowcase` renders through both `rolling` and `result` phases, `skip()` clears it immediately, floating popups decay cleanly, and enemy turns wait until the showcase finishes.
- **Verification strategy:**
  - `python -m pytest -v` (all 85+ tests including new headless UI smoke tests).
  - Manual Playtest Checklist for the user to verify the BG3-style dice feel, pacing, and readability in the live window.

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
