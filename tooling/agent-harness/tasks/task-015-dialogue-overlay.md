# Task 015 — Portrait Dialogue Overlay

- **Identifier:** `task-015`
- **Parent Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Status:** `Complete`
- **Verification Type:** Presentation (headless smoke + Playtest Checklist)

Spec criteria: 11-13. Depends on: task-014.

## Scope
- `ui/dialogue_overlay.py`: draws over the dimmed map and drives an `EventSession`: 256x256 speaker portrait, text box about 200 px tall, choices with tags, member selection for checks, Advantage preview, animated d20 with explicit Continue, outcome text, combat trigger callback. It also shows plain messages.
- Portraits from `assets/portraits/<id>.png` with a drawn placeholder.
- Optional node flag `backdrop` (loader + data) showing the existing scene art; set it only on important nodes.
- Keep `ui/event_scene.py` until task-016.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log
### Changes
- `ui/dialogue_overlay.py` (new): `DialogueOverlay` and `portrait_id_for`.
- `ui/assets.py`: `AssetProvider.get_portrait` (PNG from `assets/portraits/`, else a drawn bust).
- `EventNode.backdrop` (model and loader, boolean, default false); set on `crossroads_start`, `shrine_start`, and `gate_start`.
- Tests: `tests/test_dialogue_overlay.py` (new), `TestNodeBackdrop` in `tests/test_loader.py`.
- `ui/event_scene.py` is untouched and still wired into the game.

### Behavior notes
- The portrait id comes from the speaker name ("Innkeeper Martha" -> `innkeeper_martha`); nodes without a speaker show none.
- Every resolved choice shows its outcome text and effect chips with a Continue step; `EventSession.apply` (and combat) happens on that Continue.
- Text longer than the box is split into pages; choices appear on the last page.
- `Escape` closes a plain message and is left to the owner while an event runs.
- Party cards show the pre-roll HP until the showcase is impact-ready (QA finding 1).
- For task-016: the rules apply HP at once, so any other party HP display drawn under the overlay must be hidden while `overlay.is_open` or read `overlay.displayed_hp(member)`. The exploration portraits are not fully covered by the overlay cards (slivers show in the gaps).

### Automated (pytest)
- `python -m pytest -q`: 343 passed. The backdrop loader tests, the hidden-outcome test, and the pre-roll HP test were seen failing first.
- No `pygame` import in `core/` or `data_loader/`.

### Headless smoke
- `tests/test_dialogue_overlay.py` drives checks, roller selection, paging, combat victory, surrender and defeat, Escape, portraits, and the backdrop.
- Frames rendered at 1280x720 outside the repository and inspected: four choices, nine choices with very long labels (labels truncated, descriptions dropped), three-page text, dice panel, and outcome page. No overlap.

### User Playtest Needed (after task-016 wires the overlay in)
- [ ] Portrait, text box, and choices read well over the tavern map and over the three backdrops.
- [ ] Clicking a party portrait and `Tab` change the roller; modifiers and `ADV` follow the hovered choice.
- [ ] The d20 animates, waits for Continue, and the outcome text appears only afterwards.
- [ ] On a damaging or healing check, no HP bar on screen changes until the die settles.
- [ ] Placing `assets/portraits/innkeeper_martha.png` replaces the placeholder.
- [ ] The pace of the extra outcome step feels right.
