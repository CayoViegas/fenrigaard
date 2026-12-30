# Plan 007 — World Integration

- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Mode:** `full`
- **Environment:** Windows, Python 3.14.4, `pygame-ce 2.5.8`

## Task Sequence
Strictly sequential. Old screens stay until task-016 so the game runs after every task.

1. `tooling/agent-harness/tasks/task-012-fixed-party-and-playable-classes.md` — Playable Classes, Fixed Party, Choice Filtering
2. `tooling/agent-harness/tasks/task-013-world-state.md` — World State, Exits, Event Requests, Persistence
3. `tooling/agent-harness/tasks/task-014-world-maps.md` — Tavern, Forest, and Cavern Entrance Maps
4. `tooling/agent-harness/tasks/task-015-dialogue-overlay.md` — Portrait Dialogue Overlay
5. `tooling/agent-harness/tasks/task-016-game-flow-and-menus.md` — Game Flow, Party Sheet, Pause Menu, Game Over

No research task: the design decisions are settled in the spec.

## Spawn Log
| Step | Role | Result |
| --- | --- | --- |
| task-012 | task-coder, qa-reviewer | Pass |
| task-013 | task-coder, qa-reviewer | Pass |
| task-014 | task-coder, qa-reviewer | Pass |
| task-015 | task-coder, qa-reviewer | Fail (HP revealed during roll), fixed, then Pass |
| task-016 | task-coder, qa-reviewer | Fail (stuck movement key), fixed, then Pass |
