# Spec 007 — World Integration: Walkable Tavern, Portrait Dialogue, Fixed Party, and Journey on Maps

- **Identifier:** `spec-007`
- **Title:** World Integration
- **Mode:** `full` — Changes data schemas (maps, classes, events), replaces two scenes, and rewires the game flow.
- **Status:** `Complete` (explicitly approved and completed on 2026-12-30)

---

## Summary

Turn the game into one continuous world on the grid from spec-006. The tavern becomes a walkable map, narrative events open as portrait dialogues over the map, the party is fixed at one Fighter, Rogue, Wizard, and Cleric, and the existing journey is played by walking. Combat keeps its current screen until the tactical combat spec.

---

## Outcome

- After creating a hero, the player is standing in the tavern with a full party of four.
- The player walks to the innkeeper, rests, hears rumors, and leaves through the door.
- The journey is crossed on foot: forest crossroads, wayside shrine, and cavern gate, with dialogues, skill checks, and combats where they happen on the map.
- A surrendered enemy leads back into dialogue. Losing a fight shows Game Over and returns to character creation.

---

## Acceptance Criteria

### Party and classes
1. Classes declare in data whether they are playable. Only Fighter, Rogue, Wizard, and Cleric are; character creation offers only these.
2. A new campaign has four members: the created leader plus the companions of the other three playable classes. Recruiting and dismissing no longer exist.
3. Event choices that require only non-playable classes are not shown, and tags and Advantage hints name only playable classes. The data is kept.
4. All sixteen races remain available.

### Maps and flow
5. There are three maps: tavern, forest (crossroads and shrine), and cavern entrance.
6. A map can declare **exits** (tile, destination map, arrival position, optional required story flag). A locked exit shows a short message.
7. NPCs and triggers can start a narrative event at a given node. A resolved event does not start again in the same campaign.
8. The journey order is enforced by exits and story flags, so no stage can be skipped.
9. Leaving a combat or dialogue returns the leader to the same tile. NPC positions, resolved events, and fired triggers persist across maps for the whole campaign.
10. A guard or speaker removed by the story (for example, a defeated ambusher) no longer appears on its map.

### Dialogue
11. Dialogue shows a 256×256 speaker portrait and a text box about 200 px tall over the dimmed map. A node can ask for an illustrated backdrop, reusing the current scene art.
12. Portraits load from `assets/portraits/<id>.png`, with a drawn placeholder.
13. All current event features keep working: choice tags, choosing which member rolls, Advantage preview, the animated d20 with explicit Continue, outcome text, and HP and flag effects.

### Tavern services
14. The innkeeper offers a long rest that restores the whole party.
15. A temporary training NPC starts the current quick skirmish.
16. `C` opens a party sheet with each member's stats and actions. `Escape` closes what is open; with nothing open it opens a pause menu (Resume, New Hero, Quit).

### Combat and defeat
17. Combat starts from dialogue and uses the current combat screen. On victory, fallen members have 1 HP.
18. On defeat, a Game Over screen leads to character creation.
19. Winning with a surrender opens the surrender dialogue.
20. Finishing the cavern gate shows the existing journey summary and returns the party to the tavern, where the journey can be started again.

### Regression
21. `pytest` passes; `core/` and `data_loader/` import no `pygame`; map, event, and class files are validated with clear errors, including unknown destinations, events, and nodes.

---

## Proposed Plan

| Task | Content | Main files |
| --- | --- | --- |
| 1 | Playable flag, fixed party, choice filtering | `data/classes.json`, `core/party.py`, `core/events.py`, `core/character_creation.py`, loader |
| 2 | World state: current map, exits, event requests, persistence across maps | new `core/world.py`, `core/exploration.py`, `core/maps.py`, `data_loader/map_loader.py` |
| 3 | The three maps and their links to events | `data/maps/*.json`, `data/events.json` |
| 4 | Dialogue overlay with portraits, backdrops, and dice | new `ui/dialogue_overlay.py`, replaces `ui/event_scene.py` |
| 5 | Game flow, party sheet, pause menu, Game Over | `ui/app.py`, `ui/exploration_scene.py`, replaces `ui/tavern_scene.py` |

Removed once replaced: the tavern screen, the event screen, and the test map with its button (tests that need a map use a test fixture).

**Verification:** `pytest` (test-first) for tasks 1–3; headless smoke tests for tasks 4–5; manual playtest checklist covering a full run from creation to the cavern gate, a surrender, and a Game Over.

---

## Assumptions

- The player still chooses which party member makes each skill check.
- The existing events, checks, and encounter pools are reused; only text that depends on recruiting is adjusted.
- Spell slots, per-rest uses, and short rests arrive with tactical combat.
- State lives in memory only; saving comes later.

---

## Constraints

- Python 3.11+, `pygame-ce`, `pytest`; no new dependencies.
- English-only repository content.
- Work happens on the branch `feat/world-integration`.

---

## Non-Goals

- Tactical combat on the grid, enemies walking on maps, line of sight, fog of war.
- New story content, final art, audio, LDtk, save/load.
- Adding the other eight classes.
