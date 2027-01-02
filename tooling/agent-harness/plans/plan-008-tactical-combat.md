# Plan 008 — Tactical Combat on the Map

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Research:** none required.

| Task | Content | Depends on |
| --- | --- | --- |
| task-017 | Encounter, Action, and Participant Data | none |
| task-018 | Line of Sight, Cover, Elevation, and Reach | none |
| task-019 | Turn Engine | 017, 018 |
| task-020 | Deployment, Participants, AI, and Outcomes | 019 |
| task-021 | Combat Presentation and Input | 020 |
| task-022 | Game Flow and Old Screen Removal | 021 |

task-017 and task-018 touch disjoint files and run in parallel.

## Spawn Log

| Task | Agents | Result |
| --- | --- | --- |
| task-018 | task-coder, qa-reviewer | Pass |
| task-017 | task-coder, qa-reviewer | Pass |
| task-019 | task-coder, qa-reviewer | Pass |
| task-020 | task-coder, qa-reviewer | Pass |
| task-021 | task-coder, qa-reviewer | Pass |
| task-022 | task-coder, qa-reviewer | Pass (minor: dead merchant still recruitable, sent back for a fix) |
| task-022 (rework) | task-coder, qa-reviewer | Pass |
