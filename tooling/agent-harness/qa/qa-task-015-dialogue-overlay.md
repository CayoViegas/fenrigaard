# QA Report — Task 015 — Portrait Dialogue Overlay

- **Task:** `tooling/agent-harness/tasks/task-015-dialogue-overlay.md`
- **Parent Spec:** `spec-007` (criteria 11-13)
- **Verdict:** **Pass** (second review)

## History

The first review failed the task: party cards showed a check's HP change while the die was still rolling, on `decipher_runes`, `disarm_snare`, and `force_side_grate`.

## Re-review of the fix

`DialogueOverlay` now snapshots party HP before `resolve_choice`, and `displayed_hp` returns the snapshot until the showcase is impact-ready. `core/` rules are unchanged by the fix.

- Independent headless run over the three choices, 80 seeds each, with a wounded party so that both damage and healing occur: displayed HP stayed at the pre-roll value during the roll and matched the real value after the reveal. Covered reveal by timer, by `Space`, and by click.
- A captured rolling-phase frame shows 12/12 on the roller's card for a failing roll.
- `test_dialogue_overlay.py` has a test for the damaging case.

**Finding 1: resolved.** No open findings.

## Verified

- `python -m pytest -q`: 343 passed.
- No `pygame` import in `core/` or `data_loader/` (checked in the first review).
- The game started headlessly and kept running until a timeout (first review). `ui/event_scene.py` is still wired in.
- Criteria 11-13: 256x256 portrait with PNG or drawn placeholder, 200 px text box, validated `backdrop` flag, tags, roller selection, Advantage preview, d20 with explicit Continue, outcome text, HP and flag effects.
- Randomized headless walk of about 400 event runs: no exception and no soft lock.
- The Playtest Checklist covers the HP behavior and is correctly marked as not yet performed.

## Note for task-016

The rules apply HP at once. Any other party HP display drawn under the overlay must be hidden while `overlay.is_open` or read `overlay.displayed_hp(member)`. This needs checking in the task-016 review.

## Not Verified

- Visual quality, pacing, and input feel on a real window (user playtest after task-016).
