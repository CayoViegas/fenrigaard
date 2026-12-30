# Audit Report — Spec 007: World Integration

- **Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Plan:** `tooling/agent-harness/plans/plan-007-world-integration.md`
- **Auditor Role:** `spec-auditor`
- **Date:** 2026-12-30
- **Verdict:** **Pass** (the user playtest is still pending)

---

## 1. Lifecycle Integrity (`full` Mode)

| Check | Status | Evidence |
| --- | --- | --- |
| Mode declared | Pass | `Mode: full`, justified by schema changes, replaced scenes, and a rewired game flow |
| Explicit approval | Pass | Status line: `QA (explicitly approved by user on 2026-12-30)`; the only uncommitted change to the spec is that line |
| Artifact chain | Pass | 1 spec, 1 plan, tasks 012-016, one QA report per task; all under `tooling/agent-harness/` |
| Task order | Pass | Plan table, task dependencies, and spec task order agree |
| Role separation | Pass | Plan spawn log records `task-coder` and `qa-reviewer` per task. Not independently verifiable from the repository |
| Task and QA status | Pass | All five tasks `Complete`, all five QA verdicts `Pass` |
| Rework loops | Pass | Task 015 (HP revealed during the roll) and task 016 (stuck movement key) each failed once; fix and re-review are recorded |
| Research | N/A | Plan states none was needed |
| Completion report | Pending | Not written yet; comes after this audit |

---

## 2. Acceptance Criteria Traceability

| Criteria | Task | QA | Evidence type |
| --- | --- | --- | --- |
| 1-4 playable classes, fixed party, choice filtering | 012 (removal of recruiting in 016) | Pass | `pytest`; QA walk of every node per leader class; headless smoke |
| 5 three maps | 014 | Pass | `pytest` content tests; QA flood fill |
| 6-7 exits, event requests | 013, data in 014, wiring in 016 | Pass | `pytest`; QA probes |
| 8 journey order | 013, 014 | Pass | `pytest`; QA flood fill with chokepoints blocked |
| 9-10 persistence, removed NPCs | 013, 014, 016 | Pass | `pytest`; QA driven runs through `GameApp` |
| 11-13 dialogue, portraits, event features | 015 | Pass | `pytest` smoke tests, QA seeded runs, frame inspection |
| 14-16 long rest, training, sheet and pause | 016 | Pass | `pytest` flow tests, headless smoke |
| 17-20 combat return, Game Over, surrender, journey summary | 016 | Pass | `pytest` flow tests; QA driven runs |
| 21 regression, purity, validation | all | Pass | Full suite; import search; QA 013 |

All 21 criteria are covered. Visual readability, pacing, and input feel on a real window are **User Playtest Needed**; no artifact claims otherwise. Combat balance was not verified (task 016 decides most fights by script).

### Auditor checks

- `python -m pytest -q`: **345 passed**, matching the task 016 and QA 016 records.
- No `pygame` import statement in `core/` or `data_loader/`.
- `GameApp().run(max_frames=5)` with dummy SDL drivers completed.
- No source, data, or README reference to the removed scenes, `JourneyState`, or recruit/dismiss; the test map remains only as a test fixture.
- Branch is `feat/world-integration`; `docs/game-design.md` is ignored by Git and has no history.
- The changed and untracked files listed by Git map to the plan and tasks 012-016.

---

## 3. Scope and Design Consistency

- No non-goal was implemented (no grid combat, walking enemies, line of sight, new story content, save/load, or new classes).
- Additions not named in the spec (no restart or `Escape` quit in campaign fights, terrain ids on tiles, `wood_floor` and `wood_wall`, README controls) serve criteria 18 and 5 or the recorded follow-ups. Not scope creep.
- Outcome and backdrop edits in `data/events.json` belong to tasks 015 and 016. The task 014 log saying the file was unchanged was true at that task.
- No contradiction found between the delivered behavior and the game design document.

---

## 4. Open Items (Non-Blocking)

1. **User playtest:** the checklists in task 016 (full run) and task 015 (dialogue) are pending, and the task 012 and 014 visual items are only testable now. The completion report must say so.
2. **Pause during combat (criterion 16):** `Escape` does nothing during a campaign fight or a running event, so there is no pause menu there. This reads as consistent with the tavern-services context of the criterion; the user may want it otherwise.
3. **Long rest:** applied as soon as the innkeeper is talked to after her event, with no way to decline.
4. **Trigger `once` with an event (QA 013 finding 1):** a trigger with both a message and an event repeats the message until the event is resolved, although the `TriggerDef` docstring says `once` limits the message. No shipped map has such a trigger (per QA 013 and the task 014 log). Fix the wording or behavior before one is authored.
5. **Untested error path:** `create_campaign` raising for a playable class without a companion (QA 012).

---

## 5. Next Step

The `spec-implementer` may write `tooling/agent-harness/completion/completion-007-world-integration.md`, referencing the five QA reports and this audit, and mark the spec `Complete`.
