# QA — Task 020 Deployment, Participants, AI, and Outcomes

- **Task:** `tooling/agent-harness/tasks/task-020-battle-integration.md`
- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md` (criteria 1-4, 6-10, 22-25)
- **Reviewer:** qa-reviewer
- **Date:** 2026-12-30
- **Verdict:** Pass

## Checks run

- `python -m pytest -q`: 509 passed (matches the coder's report).
- No `pygame` import in `core/` or `data_loader/`.
- Headless smoke (`SDL_VIDEODRIVER=dummy`, `GameApp().run(max_frames=5)`): clean.
- Scratch probe (not committed): 400 seeded whole fights on the three shipped encounters, merchant
  recruited, computer creatures played by `computer_turn` and the party by random legal moves and
  actions. All ended in victory or defeat, with no exception, no desync between grid occupants and
  positions of standing creatures, and only the leader and the NPCs on the map afterwards.

## Criteria

| Criterion | Result |
| --- | --- |
| 1 | Met: the fight starts on the live grid; companions take the closest free tiles the leader can walk to. |
| 2-3 | Met: fixed lists from map data; the crossroads and cavern gate each have three enemies. |
| 4 | Met in core: `teleport` / `return_from_teleport` with a fresh practice map. Wiring is task 022. |
| 6 | Met: only listed participants react; helpers require their flag; cowards do not fight. |
| 7 | Met: a coward leaves through an exit and returns after victory. |
| 8 | Met: a downed civilian dies on victory (surrender included) unless immortal; recorded as `died_<id>`. |
| 9 | Met: every non-party team is computer-controlled. |
| 10 | Met: CHA 12 recruit choice on `tavern_prepared` sets the flag the forest helper requires. |
| 22 | Met: companions removed, downed heroes at 1 HP, leader stays on its final tile. |
| 23 | Met: defeat depends on the `party` team only. |
| 24 | Met: the surrender enemy is passed to the engine; branch resumption is task 022. |
| 25 | Met: attacks the closest target in reach this turn, otherwise closes in. Pace is presentation. |

Architecture: logic is pure, rolls use the injected RNG, fights and participants are data-driven,
and the recruit choice is data only. The coder's rule choices are consistent with the spec and the
game design document.

## Non-blocking findings

1. `finish_map_battle` returns NPCs one at a time without reserving the other homes. If the leader
   or a placed NPC holds one home, the displaced NPC may take a tile that is another lifted NPC's
   home, pushing that one aside too. Needs homes next to each other, which no shipped map has.
2. While a fight runs, `state.npc_positions` still lists lifted NPCs, and resolving an event then
   would make `remove_hidden_npcs` clear a tile a combatant may occupy. Task 022 must call
   `finish_map_battle` before the event is resumed or resolved (the coder's notes already say so).
3. In `_approach`, "closest" for movement means the cheapest walk to a tile with an attack, not tile
   distance. This is a reasonable reading of criterion 25.
4. No map-battle test covers surrender or a hero reviving a civilian; both rest on engine tests.

## Still to verify later

The recruit dialogue texts need the user playtest listed in the task. Map fights are not yet wired
into the running game (tasks 021-022).
