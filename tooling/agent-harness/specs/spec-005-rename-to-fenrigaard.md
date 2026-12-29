# Spec 005 — Rename Package and Code to Fenrigaard

- **Identifier:** `spec-005`
- **Title:** Rename Package and Code to Fenrigaard
- **Mode:** `lite` — Mechanical rename with no behavior, rule, or data schema change. It touches many files, but it is a single logical step that the existing test suite verifies.
- **Status:** `Complete` (explicitly approved and completed on 2026-12-29; minimal README added to the scope at approval)

---

## Summary

The project is now called **Fenrigaard**. Rename the Python package from `dnd2d` to `fenrigaard` and replace the old project name in code, configuration, window titles, and live harness documentation.

---

## Outcome

- The game launches with `python -m fenrigaard`.
- Every window title starts with `Fenrigaard` instead of `D&D 2D`.
- Gameplay is identical to the current `master`.

---

## Acceptance Criteria

1. The package lives in `src/fenrigaard/`, and `src/dnd2d/` no longer exists.
2. All imports in `src/` and `tests/`, plus the source-path references in the architecture boundary tests, use `fenrigaard`.
3. `pyproject.toml` declares `name = "fenrigaard"`.
4. Window captions and project-name docstrings use `Fenrigaard`. References to the **D&D 5e ruleset** stay as they are.
5. `.agent-harness/AGENTS.md` no longer states that the package is `dnd2d`.
6. `git grep -iE "dnd[-_ ]?2d" -- . ":!tooling/agent-harness"` returns at most the historical note about the former repository name.
7. `python -m pytest` passes with the same number of tests as before (125).
8. A minimal root `README.md` (in English) says what Fenrigaard is and how to install, run, and test it on Windows PowerShell.

---

## Proposed Plan

1. Move `src/dnd2d/` to `src/fenrigaard/` on the filesystem (Git detects the renames when the user stages them) and remove leftover `__pycache__` folders.
2. Replace `dnd2d` imports and paths in `src/` and `tests/`.
3. Update `pyproject.toml`, window captions in `ui/app.py`, project-name docstrings, and `.agent-harness/AGENTS.md`.
4. Add a minimal root `README.md`.
5. Verify:
   - **Automated:** `python -m pytest` (includes the headless UI smoke tests) and the `git grep` check above.
   - **User playtest:** launch with `$env:PYTHONPATH="src"; python -m fenrigaard`, confirm the window titles, and move through character creation, tavern, journey, and one combat.

---

## Assumptions

- The in-game location names (for example, The Hearthstone Tavern and Whispering Forest) are unchanged.
- No external code imports `dnd2d`, so no compatibility alias is needed.
- This spec takes the `005` identifier. The dungeon and progression milestones that earlier specs call `spec-005` and `spec-006` move to the next free identifiers.

---

## Constraints

- Work happens on the branch `refactor/rename-fenrigaard`.
- English-only repository content.
- Agents do not run Git commands that change the repository or remote.

---

## Non-Goals

- Rewriting completed specs, plans, tasks, QA, audit, or completion reports: they are historical records and keep the old name and paths.
- Renaming the local project folder.
- New branding, icons, or gameplay changes.

---

## Delivery & Verification

### Files
- Moved `src/dnd2d/` to `src/fenrigaard/` and updated imports, docstrings, and window captions.
- Updated `tests/` imports and source paths, `pyproject.toml`, and `.agent-harness/AGENTS.md`.
- Added `README.md`.

### Automated Checks
| Check | Status |
| --- | --- |
| `python -m pytest` | **Verified** — 125 passed |
| `git grep --untracked` for the old name outside `tooling/agent-harness` | **Verified** — only the historical note in `AGENTS.md` |
| `python -m fenrigaard` with `PYTHONPATH=src` and dummy SDL drivers | **Verified** — ran until stopped by a 5 s timeout, no errors |
| README install steps (`venv` + `pip install -e ".[dev]"`) | **Not Verified** |

### Playtest Checklist (`User Playtest Needed`)
1. Run `$env:PYTHONPATH="src"; python -m fenrigaard`.
2. Create a hero and check the title `Fenrigaard — Character Creation`.
3. In the tavern, recruit three companions and check the title.
4. Run **Embark on Journey** through one combat, then **Quick Skirmish**. Titles start with `Fenrigaard` and gameplay is unchanged.
