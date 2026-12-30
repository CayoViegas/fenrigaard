# Completion Report — Spec 007: World Integration

- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Mode:** `full`
- **Status:** `Complete`
- **Date:** 2026-12-30

## Delivered
- Fixed party of Fighter, Rogue, Wizard, and Cleric; `playable` flag on classes.
- World state with exits, event requests, and persistence across maps (`core/world.py`).
- Tavern, forest, and cavern entrance maps.
- Portrait dialogue overlay, party sheet, pause menu, Game Over, long rest, and training skirmish.
- Removed the tavern and event screens; the test map became a test fixture.

## Reviews
- `tooling/agent-harness/qa/qa-task-012-fixed-party-and-playable-classes.md` — Pass
- `tooling/agent-harness/qa/qa-task-013-world-state.md` — Pass
- `tooling/agent-harness/qa/qa-task-014-world-maps.md` — Pass
- `tooling/agent-harness/qa/qa-task-015-dialogue-overlay.md` — Pass
- `tooling/agent-harness/qa/qa-task-016-game-flow-and-menus.md` — Pass
- `tooling/agent-harness/audits/audit-spec-007-world-integration.md` — Pass

Tasks 015 (HP revealed during a roll) and 016 (movement key stuck after a message) failed their first review, were fixed, and passed.

## Verification
| Check | Status |
| --- | --- |
| `python -m pytest` | **Verified** — 345 passed |
| No `pygame` import in `core/` or `data_loader/` | **Verified** |
| Headless playthrough of the game flow | **Verified** |
| Look, pacing, input feel, balance | **User Playtest Needed** — checklists in tasks 015 and 016 under `tooling/agent-harness/tasks/` |

## Known Limitations
- `Escape` opens no pause menu during a campaign fight or a running event; a fight can only be left by closing the window.
- The innkeeper's long rest cannot be declined.
- A trigger with both a message and an event would repeat the message until the event resolves (no shipped map has one).
- The error for a playable class without a companion is untested.

## Post-Completion Adjustments (user playtest, 2026-12-30)
Made directly, without subagent review.
- Diagonal steps take √2 times longer while exploring.
- NPCs with `aggro_radius` (optional, needs an `event`) walk up to a leader who comes close and start the event; the chokepoint triggers remain as a fallback.
- Tests: `tests/test_approach.py`, `tests/test_exploration_motion.py`. `python -m pytest`: 355 passed.
