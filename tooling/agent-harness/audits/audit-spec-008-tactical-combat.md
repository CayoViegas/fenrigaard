# Audit Report — Spec 008: Tactical Combat on the Map

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Plan:** `tooling/agent-harness/plans/plan-008-tactical-combat.md`
- **Auditor Role:** `spec-auditor`
- **Date:** 2026-12-30
- **Verdict:** **Pass** (the user playtest is still pending)

---

## 1. Lifecycle Integrity (`full` Mode)

| Check | Status | Evidence |
| --- | --- | --- |
| Mode declared | Pass | `Mode: full`, justified by new rules, new data fields, and a replaced scene |
| Explicit approval | Pass | Status line: `QA (explicitly approved by user on 2026-12-30)`; the user's approval message was also relayed to the auditor with the session context |
| Spec revisions | Pass | The committed draft differs from the current spec (bystanders, civilian death, revival, practice map, ranged penalty). The relayed messages show these decided before approval, and the game design change log matches. Their order cannot be proved from Git |
| Artifact chain | Pass | 1 spec, 1 plan, tasks 017-022, one QA report per task |
| Task order | Pass | Plan dependencies and task files agree |
| Role separation | Pass | Plan spawn log records `task-coder` and `qa-reviewer` per task. Not independently verifiable from the repository |
| Task and QA status | Pass | All six tasks `Complete`, all six QA verdicts `Pass` |
| Rework loops | Pass | Task 022: a dead merchant could still be recruited; fix and re-review are recorded |
| Research | N/A | The plan states none was needed |
| Completion report | Pending | Not written yet; comes after this audit |

---

## 2. Acceptance Criteria Traceability

| Criteria | Task | QA | Evidence type |
| --- | --- | --- | --- |
| 1-4 fights on the map, fixed encounters, practice map | 017, 020, 022 | Pass | `pytest` data and flow tests; headless smoke |
| 5 initiative | 019 | Pass | Reuses `start_combat`; `pytest` |
| 6-10 bystanders, death, recruit | 017, 020, 022 | Pass | `pytest`, including the dead-merchant case |
| 11-14 turns and opportunity attacks | 018, 019 | Pass | `pytest`; QA 018 brute-force pathfinding check |
| 15-19 range, sight, cover, elevation, penalty | 017, 018, 019 | Pass | `pytest`; QA 018 line-of-sight oracle |
| 20 resolution and animated die | 019, 021 | Pass | `pytest`; headless smoke |
| 21-24 downed, revival, outcomes, surrender | 019, 020, 022 | Pass | `pytest` rule and flow tests |
| 25 provisional enemy behavior | 020 (pace in 021) | Pass | `pytest`; pace is User Playtest Needed |
| 26-27 controls and information | 021, 022 | Pass | Event-driven smoke tests, inspected frames; see 4.2 |
| 28 regression, purity, validation | all | Pass | Full suite; import search; loader tests |

All 28 criteria are covered. Visuals, pacing, input feel, and balance on a real window are **User Playtest Needed**; the consolidated checklist is in task 022 (with one rework item), and the recruit dialogue items are in task 020. No artifact claims otherwise. The coward behavior has no example on the demo maps and rests on tests only, as the spec states.

### Auditor checks

- `python -m pytest -q`: **521 passed**, matching the task 022 and QA 022 records.
- No `pygame` import statement in `core/` or `data_loader/`.
- `GameApp().run(max_frames=5)` with dummy SDL drivers completed.
- No source, test, data, or README reference to the removed scene, the distance-free API, or `EncounterPool`.
- Branch is `feat/tactical-combat`; `docs/game-design.md` is ignored by Git.
- The changed and untracked files listed by Git map to the plan and tasks 017-022.

This audit did not repeat task QA; code was read to check traceability and scope.

---

## 3. Scope and Design Consistency

- No non-goal was implemented (no areas, saving throws, resources, AI profiles, fog of war, or defender behavior).
- Additions not named in the spec (`data/allies.json`, hiding beaten NPCs during the post-fight dialogue, leaving death flags out of the journey summary, `core/turns.py` instead of extending `core/combat.py`) serve the acceptance criteria. Not scope creep.
- No contradiction found between the delivered behavior and the game design document. Attack on sight stays with spec-011.
- No unresolved blockers.

---

## 4. Open Items (Non-Blocking)

1. **User playtest:** the checklists above are pending. The completion report must say so.
2. **Camera and mouse (criterion 26):** every action works with the mouse, but looking around uses only `WASD`/arrows. QA 022 noted that long-range targets can start off screen or behind the panels. Ask the user in the playtest whether this is acceptable.
3. **Interpretations for the user to confirm:** any step out of a tile adjacent to a hostile provokes, even if the mover stays adjacent; bystander allies and enemies never revive or Dash (enemies); a recruited merchant can die; recruiting is offered only when the first tavern choice is not to leave at once.
4. **Merchant after death or across journeys:** the tavern text and first choice still mention him, and `merchant_recruited` carries over to a restarted journey like other story flags.
5. **Surrender presentation:** a surrendered goblin is drawn back at its original post during the dialogue (QA 022).
6. **Leftover data:** `crypt_patrol` in `data/encounters.json` is no longer used by any map or event, and the `goblin_ambush` description still speaks of vermin.

---

## 5. Next Step

The `spec-implementer` may write `tooling/agent-harness/completion/completion-008-tactical-combat.md`, referencing the six QA reports and this audit, and mark the spec `Complete`.
