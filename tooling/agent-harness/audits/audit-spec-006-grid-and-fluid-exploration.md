# Audit Report — Spec 006: Unified Grid, Map Data, Camera, and Fluid Exploration

- **Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md`
- **Plan:** `tooling/agent-harness/plans/plan-006-grid-and-fluid-exploration.md`
- **Auditor Role:** `spec-auditor`
- **Date:** 2026-12-29
- **Verdict:** **Pass** (the user playtest is still pending)

---

## 1. Lifecycle Integrity (`full` Mode)

| Check | Status | Evidence |
| --- | --- | --- |
| Mode declared | Pass | `Mode: full`, justified by new core systems and a new map schema |
| Explicit approval | Pass | Status line: `QA (explicitly approved by user on 2026-12-29)`. Relies on the recorded line; the auditor did not see the approval itself |
| Artifact chain | Pass | 1 spec, 1 plan, tasks 008-011, one QA report per task; all under `tooling/agent-harness/`; no root-level harness folders |
| Task order | Pass | Plan, task dependencies, and spec task order agree |
| Role separation | Pass | Plan spawn log records `task-coder` and `qa-reviewer` per task. Not independently verifiable from the repository |
| Task and QA status | Pass | All four tasks `Complete`, all four QA verdicts `Pass` |
| Rework loop | Pass | Task 008 failed QA once (one-way diagonals); the fix, regression tests, and re-review are recorded |
| Research | N/A | Plan states none was needed |
| Completion report | Pending | Not written yet; comes after this audit |

---

## 2. Acceptance Criteria Traceability

| Criteria | Task | QA | Evidence type |
| --- | --- | --- | --- |
| 1-6 grid, step rules, A* | 008 (criterion 4 also 010) | Pass | `pytest`; QA probes (symmetry, A* against Dijkstra) |
| 4, 7, 8 occupancy, tick, requests | 010 | Pass | `pytest`; QA randomized probe |
| 9-10 map data and loader | 009 | Pass | `pytest`; QA mutation and connectivity probes |
| 11-17 presentation and controls | 011 | Pass | `pytest` (camera), headless smoke, QA synthetic-input driver, frame inspection |
| 18 regression and purity | all, final in 011 | Pass | Full suite; import search |

All 18 criteria are covered. Movement feel, tween smoothness, camera motion, and on-screen readability (criteria 11, 13, 15) are **User Playtest Needed**; no artifact claims otherwise.

### Auditor checks

- `python -m pytest -q -p no:cacheprovider` with dummy SDL drivers: **257 passed**.
- No `pygame` import statement in `core/` or `data_loader/`.
- Branch is `feat/grid-exploration`; `docs/game-design.md` is ignored by Git.
- Every changed or untracked file maps to the plan and tasks 008-011. The diffs of `ui/app.py` and `ui/tavern_scene.py` are limited to the temporary map entry and `Escape` handling.

---

## 3. Scope and Design Consistency

- No non-goal was implemented (no grid combat, enemies, dialogue portraits, walkable tavern, party changes, or save/load).
- Small presentation additions not named in the spec: NPC name labels, a header with the map name and control hints, and a marker on unfired triggers. They serve the test map and are not blocking.
- No contradiction found between the delivered behavior and the game design document.
- The spec diff also rewords one Non-Goals line to name `spec-007`; it matches the roadmap and does not change scope.

---

## 4. Open Items (Non-Blocking)

1. **User playtest:** the 12-step Playtest Checklist in task 011 is pending. The completion report must say so.
2. **`ground_effects` (criterion 1):** the tile exposes it, but neither `terrains.json` nor the map format can author it. Acceptable while it has no behavior and is meant for temporary effects; revisit in the combat spec.
3. **Terrain visuals:** the loaded grid keeps no terrain id, so any terrain with cost above 1 is drawn as mud. Revisit before a second difficult terrain.
4. **Map authoring:** reachability of NPCs and triggers is not enforced by the loader; an unreachable waypoint fails when the exploration state is built (the app catches it and reports it).
5. **Adjacency:** interaction ignores wall corners and height differences.
6. **Input feel:** a tap made and released during a tween is dropped.
7. **Process note:** task 011 scene tests were written after the scene, as disclosed in the task.

---

## 5. Next Step

The `spec-implementer` may write `tooling/agent-harness/completion/completion-006-grid-and-fluid-exploration.md`, referencing the four QA reports and this audit, and mark the spec `Complete`.
