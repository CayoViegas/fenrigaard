# Task 012 — Playable Classes, Fixed Party, Choice Filtering

- **Identifier:** `task-012`
- **Parent Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Status:** `Complete`
- **Verification Type:** Pure Logic (`pytest` TDD) + small UI adjustment (smoke)

Spec criteria: 1-4.

## Scope
- `data/classes.json`: a `playable` flag (true only for fighter, rogue, wizard, cleric), validated by the loader. All class and companion data stays.
- `create_campaign`: active party is the leader plus one companion for each other playable class; the tavern roster starts empty. `recruit_companion` / `dismiss_companion` stay until task-016 removes them with the tavern screen.
- Character creation offers only playable classes; all 16 races stay.
- Choices whose `required_classes` contain no playable class are not returned as visible choices; a helper exposes only playable classes for tags and Advantage hints, and the current event screen uses it.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### Implementation notes
- `classes.json` entries carry a required boolean `playable`; `CharacterClass.playable` holds it.
- `build_player_character` rejects non-playable classes; character creation lists only playable ones. Companion building is unrestricted.
- `CampaignState.playable_classes` is set by `create_campaign`, which raises if a playable class has no companion. Companions join in `companions.json` order.
- `playable_only()` in `core/events.py` filters the class names used in tags and lock reasons. Choices that require only non-playable classes are omitted by `get_available_choices`; `resolve_choice` rejects them as not available.
- The event screen needed no code change: its tags come from `get_available_choices`, and it names no Advantage classes (the `ADV` badge is per party member, all playable).
- The character creation footer no longer mentions recruiting.

### Test changes for the new behavior
- Recruit/dismiss tests dismiss the companions first; tavern smoke no longer recruits and creates a cleric instead of a paladin.
- `test_evaluates_flags_classes_and_races` leads with a wizard, because Lyra (high elf) would otherwise satisfy the race choice.

### Automated (pytest) - passed
- TDD: the new tests failed at collection (`playable_only` missing) before implementation.
- `python -m pytest -q`: 267 passed, including the no-`pygame` import check for `core/` and `data_loader/`.

### Headless Smoke (`SDL_VIDEODRIVER=dummy`) - passed
- For each of the four leader classes: creation, tavern, and journey start rendered with a party of four.
- `GameApp.run(max_frames=3)` completed. Creation and tavern frames were inspected.

### User Playtest Needed
Run `$env:PYTHONPATH="src"; python -m fenrigaard` (PowerShell; the variable is unnecessary if the package is installed).
- [ ] Character creation shows only Cleric, Fighter, Rogue, Wizard, and all 16 races.
- [ ] The tavern opens with 4/4 and an empty companion roster for each leader class.
- [ ] Journey choices show tags naming only playable classes (for example `[ROGUE]`, not `[BARD / ROGUE]`).

### Known leftovers
- The tavern screen keeps Dismiss and an empty roster until task-016.
- `README.md` still says the player recruits a party at the tavern; not edited here.
