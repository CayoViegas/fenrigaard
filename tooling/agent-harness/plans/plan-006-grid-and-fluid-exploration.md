# Plan 006 — Unified Grid, Map Data, Camera, and Fluid Exploration

- **Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md`
- **Mode:** `full`
- **Environment:** Windows, Python 3.14.4, `pygame-ce 2.5.8`

## Task Sequence
Strictly sequential: each task depends on the previous one.

1. `tooling/agent-harness/tasks/task-008-grid-and-pathfinding.md` — Grid, Step Rules, and Pathfinding
2. `tooling/agent-harness/tasks/task-009-map-data-and-loader.md` — Map Schema, Loader, and Test Map
3. `tooling/agent-harness/tasks/task-010-exploration-state.md` — Exploration State: Movement, Patrols, Triggers
4. `tooling/agent-harness/tasks/task-011-exploration-scene.md` — Exploration Scene, Camera, Sprites, and Controls

No research task: the design decisions are settled in the spec.

## Spawn Log
| Step | Role | Result |
| --- | --- | --- |
| task-008 | task-coder, qa-reviewer | Fail (diagonal corner rule), fixed, then Pass |
| task-009 | task-coder, qa-reviewer | Pass |
| task-010 | task-coder, qa-reviewer | Pass |
| task-011 | task-coder, qa-reviewer | Pass |
