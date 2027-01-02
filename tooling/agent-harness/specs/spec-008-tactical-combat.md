# Spec 008 — Tactical Combat on the Map

- **Identifier:** `spec-008`
- **Title:** Tactical Combat on the Map
- **Mode:** `full` — New core combat rules, new data fields for actions and maps, and a replaced scene.
- **Status:** `Complete` (explicitly approved and completed on 2026-12-30)

---

## Summary

Fights happen on the exploration map. Each creature moves on the grid, and range, line of sight, cover, and elevation matter. The separate distance-free combat screen is removed. Spells with areas, saving throws, limited resources, and rests come in spec-009.

---

## Outcome

- When a dialogue turns into a fight, the three companions appear beside the leader and combat starts on the same map, against the enemies standing there.
- On each hero's turn the player sees the reachable tiles, moves, uses an action and a bonus action, and ends the turn.
- Walls block sight, obstacles give cover, high ground helps, and leaving an enemy's reach provokes an attack.
- After victory the companions rejoin the leader and exploration continues from where the leader stands.

---

## Acceptance Criteria

### Starting a fight
1. Fights from the story start on the current map. Companions are placed on the closest free tiles reachable from the leader.
2. Each map declares its encounters: a fixed list of enemies, each tied to a visible NPC (using its current position) or to a fixed tile. No random enemy groups.
3. The crossroads and the cavern gate each have an encounter.
4. The training drill teleports the party to a separate practice map, runs its encounter, and returns the party to where it was.
5. Initiative is `d20 + DEX modifier` per creature.

### Bystanders
6. Each encounter lists in data the bystanders and patrols that react, each with a behavior: **helper** (fights beside the party only if convinced beforehand) or **coward** (flees). Anyone too far away, or not listed, stays out.
7. A fleeing creature that gets off the map is gone from the fight and returns only after a victory.
8. A civilian at 0 HP is downed and **dies if nobody revives them before the fight ends**, even after a victory. Death is permanent and recorded for the story. NPCs marked **immortal** always get back up. Only enemies can hurt civilians.
9. Bystanders fighting beside the party are controlled by the computer.
10. In the tavern dialogue with the innkeeper, the player can try to recruit the traveling merchant with a skill check. On success the merchant appears at the crossroads fight as a helper.

### Turns
11. A turn offers movement (default 6 tiles, split freely around actions), one action, and one bonus action. The player can end it at any time.
12. A diagonal costs 1, difficult terrain 2, and climbing one level +1. No corner cutting. Creatures pass through allies but cannot end on them or cross enemies.
13. **Dash** (action) adds the base movement again. **Disengage** (action) prevents opportunity attacks for the rest of the turn.
14. Leaving a tile adjacent to a standing hostile melee creature provokes one automatic opportunity attack. Each creature makes at most one per round.

### Attacking
15. Actions declare in data their range in tiles and whether they cost an action or a bonus action. Second Wind is a bonus action; all other current actions cost an action.
16. A target needs to be in range and in line of sight. Walls, pillars, trees, and ground higher than both ends block sight.
17. A ranged attack against a target with an obstacle beside it, on the attacker's side, faces **+2 AC** (half cover).
18. Attacking from higher ground gives **+2** to the attack roll, from lower ground **−2**. Melee reaches at most one level up or down.
19. A ranged attack roll made with a standing hostile creature adjacent to the attacker takes **−1**. Automatic hits are not affected.
20. Attack resolution, critical hits, automatic hits, healing, and defensive actions keep their current rules, including the animated d20.

### Ending a fight
21. A hero or ally at 0 HP is downed: it stays on the tile and is ignored by enemies. A **bonus action** from an adjacent ally brings it back with **1 HP**. Healing also works.
22. Victory removes the companions from the map, raises downed heroes and fighting allies to 1 HP (civilians follow rule 8), and leaves the leader on the final tile.
23. All four heroes downed leads to Game Over, whatever the allies do.
24. The goblin surrender and the story branches after victory or surrender work as before.

### Provisional enemy behavior
25. An enemy attacks a standing hero or ally it can reach this turn, preferring the closest; otherwise it moves toward the closest one. Enemy turns play at a readable pace.

### Controls
26. The mouse drives everything: reachable tiles are highlighted, hovering previews the path and its cost, the action bar shows what is available, and valid targets are marked. Number keys select actions and `Space` ends the turn.
27. The screen shows turn order, HP, remaining movement, and a combat log, including why a target cannot be chosen.

### Regression
28. `pytest` passes; `core/` and `data_loader/` import no `pygame`; encounter and action data are validated with clear errors.

---

## Proposed Plan

| Task | Content | Main files |
| --- | --- | --- |
| 1 | Action range and cost; map encounters, participants, and practice map, with validation | `data/actions.json`, `data/maps/*.json`, `data/encounters.json`, `core/models.py`, `core/maps.py`, loaders |
| 2 | Line of sight, cover, elevation, reachable tiles | new `core/sight.py`, `core/pathfinding.py` |
| 3 | Turn engine: movement, action economy, opportunity attacks, downed heroes | `core/combat.py` |
| 4 | Deployment, map integration, provisional enemy behavior | new `core/battle.py`, `core/world.py` |
| 5 | Combat presentation and input over the map | new `ui/combat_hud.py`, `ui/exploration_scene.py`, `ui/world_scene.py` |
| 6 | Game flow wiring; remove the old combat screen | `ui/app.py`, `ui/combat_scene.py` (removed) |

**Verification:** `pytest` (test-first) for tasks 1–4; headless smoke tests for tasks 5–6; manual playtest of the crossroads, the cavern gate, the training drill, a surrender, and a defeat.

---

## Data & Extensibility Impact

- `actions.json` gains `range` and `cost`.
- NPCs gain an `immortal` flag; encounters list participants and behaviors.
- Maps gain `encounters`; an event's combat id must exist in the map where the event starts.
- `encounters.json` keeps names and the surrender rule; the random group fields are removed.
- Adding a fight means editing data only.

---

## Assumptions

- Movement cannot be undone.
- The crossroads and the cavern gate have three enemies each and the drill two; numbers are tuned by playtest.
- The coward behavior has no example on the demo maps and is covered by tests.

---

## Constraints

- Logic stays free of `pygame`; rolls use the injected random generator.
- Placeholder art through the existing sprite pipeline.
- All repository content in English.

---

## Non-Goals

- Areas of effect, saving throws, spell slots, resource limits, Sneak Attack rules, rests (spec-009).
- Enemy AI profiles (spec-010).
- City guards (defender behavior), attacking civilians on purpose, and reputation: later, with populated cities.
- Fog of war and enemies that attack on sight (spec-011, dungeon).
- Fleeing by the heroes, items, forced movement and falling damage, ground effects, death saves.

---

## Risks

- **Size:** this replaces the whole combat loop; the six tasks are ordered so the game keeps running until the old screen is removed.
- **Balance:** fixed groups and positions may be too easy or too hard until playtested.
