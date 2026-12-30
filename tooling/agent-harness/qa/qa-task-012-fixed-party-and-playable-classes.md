# QA Review — Task 012: Playable Classes, Fixed Party, Choice Filtering

- **Task:** `tooling/agent-harness/tasks/task-012-fixed-party-and-playable-classes.md`
- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md` (criteria 1-4)
- **Verdict:** **Pass**

## Criteria

| Criterion | Result | Evidence |
| --- | --- | --- |
| 1. Playable flag in data; creation offers four classes | Pass | All 12 class entries carry `playable`; the loader rejects non-boolean values; creation UI filters; `build_player_character` rejects others. |
| 2. Fixed party of four | Pass | Checked all four leader classes against real data: each gets one of each playable class; the tavern roster is empty. Removal of recruit/dismiss is assigned to task-016. |
| 3. Non-playable choices hidden; tags and hints name only playable classes | Pass | Choices requiring only non-playable classes are omitted and rejected by `resolve_choice`; mixed requirements show only the playable class. The event screen names no Advantage classes (per-member `ADV` badge only). Data is kept. |
| 4. All sixteen races remain | Pass | Race data and race list untouched. |
| Architecture | Pass | No `pygame` import in `core/` or `data_loader/`; the flag is data-driven. |

## Independent Verification

- `python -m pytest -q`: 267 passed.
- Headless (`SDL_VIDEODRIVER=dummy`): `GameApp.run(max_frames=3)` completed.
- Walked every event node with a campaign for each leader class: no node is left without an available choice.
- The test changes follow the new behavior. The removed smoke steps (recruiting, blocked embark, roster scroll) depended on a non-empty roster; the party gate keeps unit coverage.

## Non-blocking Notes

- The `ValueError` raised by `create_campaign` when a playable class has no companion has no test.
- `README.md` still describes recruiting; task-016 covers the update.

## Playtest

The checklist in the task is concrete and marked as pending the user. Visual behavior was not verified by hand in this review.
