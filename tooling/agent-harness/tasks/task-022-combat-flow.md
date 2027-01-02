# Task 022 — Game Flow and Old Screen Removal

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Status:** `Complete`
- **Verification Type:** Presentation and glue — headless smoke + Playtest Checklist

Spec criteria: 1, 4, 10, 22-24, 28. Depends on: 021.

## Scope
- Events start battles on the map; victory, surrender, and Game Over routing; training drill teleports to the practice map and back.
- Remove `ui/combat_scene.py`, the distance-free API, and the random encounter fields; update tests and README.

## Acceptance Criteria
- The scope and the listed spec criteria are met.
- `python -m pytest` passes; no `pygame` import in `core/` or `data_loader/`.
- The game still runs after this task. All repository content is in English.

## Verification Log

### 2026-12-30 - task-coder

**Delivered**
- `ui/world_scene.py`: runs fights on the map with `CombatHud`. Events start them; the drill teleports to the practice map and returns. On the result, `finish_map_battle` runs first and once, then Game Over, the return from the drill, or the view resync and the event's victory or surrender node. Escape cancels a selection, then opens the pause menu, which freezes the fight.
- `ui/app.py`: the world reports only Game Over; the separate combat scene is gone.
- `ui/exploration_scene.py`: `hide_npcs`, so beaten NPC enemies are not drawn standing while the post-fight dialogue runs.
- `ui/combat_hud.py`: `release_keys`; consecutive walk steps chain without a standing frame, and the log is wrapped incrementally (QA 021 findings 1 and 2).
- Removed `ui/combat_scene.py`, the distance-free API (`roll_encounter`, `get_valid_targets`, `perform_action`, `choose_enemy_action`), and the random encounter fields. `EncounterPool` is now `EncounterInfo` (name, description, surrender rule). The event field `trigger_combat_pool_id` keeps its name.
- `README.md`: combat controls. Tests updated; rules formerly tested through `perform_action` are tested through `resolve_action`, and the defend expiry through the turn engine.

**Automated (pytest)**
- `python -m pytest -q`: 518 passed.
- The walk-gap test was confirmed to fail without the chaining fix.
- No `pygame` import in `core/` or `data_loader/` (searched).

**Headless smoke** (`SDL_VIDEODRIVER=dummy`)
- `tests/test_game_flow.py` plays with input events: crossroads ambush to surrender and on to the end of the journey, gate victory, drill taken twice and drill defeat to Game Over, Escape and pause in a fight, recruited merchant at the crossroads. Where noted in the helpers, hit points or the outcome are forced.
- `GameApp().run(max_frames=5)` exited cleanly.
- Frames of the whole flow (ambush, fight, surrender, drill, pause, return, gate, defeat, Game Over) were rendered to PNG outside the repository and inspected.

**User playtest needed** (consolidated checklist for spec-008)

Launch with `python -m fenrigaard`.

*Tavern and drill*
1. Talk to the Training Master and press Esc: nothing happens. Talk again and continue: you are on the practice yard with three companions and two bandits.
2. Win: you are back on the same tavern tile; fallen heroes have 1 HP. The drill can be taken again.
3. Talk to Martha, pick a choice other than leaving, and try to recruit the merchant.

*Crossroads*
4. Approach the goblins and charge: the fight starts where you stand, with no screen change. If recruited, the merchant is there and acts on its own.
5. Win with a goblin as the last enemy: it surrenders and its dialogue follows. Exploration resumes with the leader on the tile where the fight ended.

*Cavern gate*
6. Fight the raiders and win: the victory dialogue and the journey summary follow.
7. Lose a fight: the Defeat banner leads to Game Over and a new hero.

*Controls and rules (any fight)*
8. Blue tiles show the reach; hovering shows path and cost; a red "!" marks a provoking step. Diagonals cost 1, mud 2, climbing +1.
9. Attack with the preselected action; the d20 rolls and HP changes only after it settles.
10. Click an ally with an attack selected, or a target behind a wall or out of range: the reason is shown.
11. Check the log for high or low ground, half cover (+2 AC), and "enemy adjacent" (-1) on ranged attacks.
12. Number keys (self actions need a second press), Dash, Disengage, Space, right-click, WASD, mouse wheel on the log.
13. Let a hero fall and revive it from an adjacent ally with the bonus action.
14. Esc cancels the selection; Esc again pauses. Resume continues the same fight.

*Feel to judge*
15. Enemy turn pace, walk animation, camera movement, and whether the group sizes and positions are fair (the fight starts with the goblins already close).
16. A turn starts with the first attack selected; Dash and Disengage need one press.

### 2026-12-30 - task-coder (rework: criterion 8, permanent civilian death)

**Fixed** (QA finding 1)
- `data/events.json`: `recruit_merchant` has `forbidden_flags: ["died_merchant"]`. The dialogue lists only available choices, so the choice is hidden and the flag name is not shown. The `set_out` description no longer mentions the merchant.
- `ui/menus.py`: the journey summary leaves `died_<id>` flags out (`JourneySummary.intel_lines`, using `is_death_flag` from `core/battle.py`).

**Automated (pytest)**
- New tests in `tests/test_dialogue_overlay.py`; the dead-merchant and summary cases failed before the fix.
- `python -m pytest -q`: 521 passed. No `pygame` import in `core/` or `data_loader/` (searched).

**Headless smoke** (`SDL_VIDEODRIVER=dummy`)
- `GameApp().run(max_frames=5)` with `PYTHONPATH=src` exited cleanly.

**User playtest needed**
- After the merchant has died, restart the journey and reach Martha's second dialogue: no recruit choice, and the journey summary shows no "Died ..." line.

**Not changed**
- Tavern narrative text still mentions a merchant by the fire (including the first-choice "Question the trembling merchant") after he has died.
