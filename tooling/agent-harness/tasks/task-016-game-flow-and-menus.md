# Task 016 — Game Flow, Party Sheet, Pause Menu, Game Over

- **Identifier:** `task-016`
- **Parent Spec:** `tooling/agent-harness/specs/spec-007-world-integration.md`
- **Status:** `Complete`
- **Verification Type:** Presentation and glue (headless smoke + Playtest Checklist)

Spec criteria: 9, 14-21. Depends on: task-015.

## Scope
- `ui/app.py` and `ui/exploration_scene.py`: creation -> tavern map; travel through exits; dialogue overlay; combat on the current combat screen and return to the same tile; surrender returns to the surrender dialogue.
- Services: long rest at the innkeeper; training starts the quick skirmish.
- `C` party sheet (stats and actions of each member); `Escape` closes what is open, otherwise opens a pause menu (Resume, New Hero, Quit). `Escape` never abandons a running event.
- Game Over screen on any defeat, then character creation. Cavern gate completion shows the journey summary, returns the party to the tavern, and resets the journey.
- Remove `ui/tavern_scene.py`, `ui/event_scene.py`, `JourneyState`, recruit/dismiss, the test map and its button; tests that need a map use a fixture. Update `README.md` if it describes removed features.

## Follow-ups from earlier tasks
- Placeholder readability: tiles keep their terrain id so the renderer can tell trees, tables, pillars, rock, and indoor floor (tavern) apart.
- Reword the `depart_immediately` outcome in `tavern_rumors`: the party now walks to the door instead of stepping straight into the forest.
- Resync the scene after `resolve_event`, `use_exit`, or `reset_journey`; drop pending click targets and actors of removed NPCs.
- Game Over creates a fresh campaign and `WorldState` (not `reset_journey`).

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log
### Changes
- `ui/world_scene.py` (new): routes map requests to the dialogue overlay, services, travel, combat, menus, and the journey summary.
- `ui/exploration_scene.py`: map view only; hands requests to its owner, stops routes and held keys on every request, `resync()`, terrain-aware placeholders.
- `ui/app.py`: creation -> tavern, combat and return, Game Over, quit from the pause menu; `load_content()`.
- New `ui/party_sheet.py`, `ui/menus.py` (pause, journey summary), `ui/game_over_scene.py`, `ui/widgets.py`.
- `ui/combat_scene.py`: `allow_restart` (default True). Campaign fights pass False: no reroll with `R` or a button, and `Escape` does not quit. Without this a defeat could be rerolled instead of ending the run.
- `Tile.terrain` kept by the map loader; new terrains `wood_floor` and `wood_wall`, used by the tavern.
- `tavern_rumors` `depart_immediately` outcome reworded.
- Removed `ui/tavern_scene.py`, `ui/event_scene.py`, `JourneyState`, recruit/dismiss and `tavern_companions`; `test_grounds.json` moved to `tests/fixtures/maps/` (loaded by `tests/map_fixtures.py`). README updated.

### Behavior notes
- The innkeeper's long rest happens as soon as she is talked to after her event, with a confirmation message.
- The training master's message must be continued to start the skirmish; `Escape` declines.
- `Escape` does nothing during a running event, a fight, or on Game Over. On the journey summary it returns to the tavern. On the character creation screen it still quits.
- Party portraits on the map are hidden during events, so HP is only shown by the overlay.
- Story flags and party HP carry over when the journey is restarted.

### Test changes
- Replaced the tavern/event scene and `JourneyState` tests with `tests/test_game_flow.py`; surrender routing is still covered by a fight played through input to a real goblin surrender.
- Recruit/dismiss tests removed; the full-party gate keeps one test.
- One new loader test for terrain ids (seen failing first).

### Automated (pytest)
- `python -m pytest -q`: 342 passed (343 before the task).
- No `pygame` import in `core/` or `data_loader/`.

### Headless smoke
- `tests/test_game_flow.py`: full journey on foot (locked door, rumors, long rest, crossroads fight and surrender, shrine, cavern gate, summary, tavern), training defeat -> Game Over -> creation, won skirmish (same tile, fallen at 1 HP), menus, `Escape` during an event, quit through the app loop.
- `GameApp.run(max_frames=5)` with dummy drivers.
- Key frames rendered to PNG outside the repository and inspected (tavern, dialogue, party sheet, pause, forest, combat, surrender, cavern, summary, training offer, defeat, Game Over, creation). Fixed from that inspection: the combat screen still advertised `R`/`Esc` in campaign fights.
- Fights in the playthrough are decided by the test (except the surrender), so balance was not verified.

### Playtest Checklist (User Playtest Needed)
- [ ] Create a hero: you stand in the tavern; the door is locked until Martha is heard.
- [ ] Tavern, forest, and cavern read well: planks and timber walls, rock, trees, tables, pillars.
- [ ] Walking with keys and clicks stays fluid; a held key stops when a dialogue opens.
- [ ] Talking to Martha again rests the party; the training master's drill can be accepted and declined.
- [ ] `C` shows the four sheets legibly; `Esc` opens the pause menu; Resume, New Hero, and Quit work.
- [ ] Crossroads: a failed check or a charge starts combat; winning returns to the same tile; a surrender opens the goblin dialogue; removed goblins are gone.
- [ ] Lose a fight: Game Over, then character creation, and the new run is fresh.
- [ ] Reach the cavern gate: summary, back in the tavern, journey playable again.
- [ ] The leader is not badly hidden behind rock in the narrow gaps.

### Rework after QA (2026-12-30)
- Fixed finding 1: `WorldScene._on_request` stops the view before handling any request, so a key pressed while the last step finishes is not left held.
- Added tests: the locked-exit regression (seen failing first), `Escape` quitting from character creation through `GameApp.run`, and the mouse path through the dice in the overlay.
- `python -m pytest -q`: 345 passed.
