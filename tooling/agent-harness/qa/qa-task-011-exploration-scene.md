# QA Review — Task 011: Exploration Scene, Camera, Sprites, and Controls

- **Task:** `tooling/agent-harness/tasks/task-011-exploration-scene.md`
- **Parent Spec:** `tooling/agent-harness/specs/spec-006-grid-and-fluid-exploration.md` (criteria 11-18)
- **Verdict:** **Pass** (movement feel, camera motion, and readability on a real display still need the user playtest)

## Independent Verification

Windows, Python 3.14.4, pygame-ce 2.5.8, dummy video and audio drivers.

- `python -m pytest -q -p no:cacheprovider`: 257 passed.
- A temporary driver script outside the repository fed synthetic events and time steps to the scene:

| Check | Result |
| --- | --- |
| Held key at 30, 60, and 144 fps | No stalled frame between tiles; camera moves monotonically |
| Tween duration | 0.17 s nominal; about 0.18 s when quantized to 60 fps |
| Short tap; two keys pressed 20 ms apart | One step; one diagonal step facing sideways |
| Opposite keys; focus loss | No movement; held keys dropped |
| Click route; wall click; `Escape` during a route; held key over a route | Route is followed; ignored; cancelled without leaving; held key wins |
| Trigger message | Shown after the step ends; movement stops; `Escape` while pending does not leave; click and `Escape` behave as specified |
| Patrol blocking | Stepping into the guard is refused without a tick; the guard waits when the leader is in its way; no overlap |
| Click-to-talk from 250 random starting states | Always reached the NPC and opened the message (at most 31 steps) |
| 20,000 random inputs with varied time steps | No exception; drawn and logical positions never diverged |

- Rendered frames (tavern, spawn, stairs and plateau) were inspected: the new button fits the top bar, and walls, pillars, stairs, height levels, portraits, names, and header are distinct.

## Criteria

| # | Result | Note |
| --- | --- | --- |
| 11 | Met | 640x360 world surface scaled 2x; 32x48 frames anchored at the tile bottom; UI drawn at 1280x720 |
| 12 | Met | Six layers in the specified order; VFX and lighting are empty; walls, pillars, and characters are Y-sorted |
| 13 | Met | See the checks above |
| 14 | Met | See the checks above |
| 15 | Met | Camera math is covered by `tests/test_camera.py` |
| 16 | Met | Sheet loading and placeholders are covered by a smoke test |
| 17 | Met | 72x72 portraits with HP for the current party |
| 18 | Met | All tests pass, including the no-`pygame` check; only the test map scene consumes `Escape`; the tavern change is limited to the new button |

Architecture, scope, and language: `core/` and `data_loader/` stay free of `pygame`; maps and terrain stay data-driven; no new dependencies; content is in English. The Playtest Checklist is concrete and does not claim unverified visual results.

## Non-Blocking Observations

1. A tap made and released while a step is still tweening is dropped. The spec only requires held keys and routes to continue, so this is a feel item for the playtest.
2. Ground art is inferred from tile attributes (`movement_cost > 1` draws mud). A future difficult terrain such as snow would look like mud until the grid keeps a terrain or visual id.
3. A click on the header box or on an NPC name label moves the leader to the tile behind it. Only portraits block clicks.
4. An NPC's sprite rectangle extends 16 px into the tile above, so a click there selects the NPC instead of that tile.
5. A new campaign has only the leader in the party, so one portrait appears until companions are recruited. Recruit some before checking step 1 of the Playtest Checklist if several portraits are expected.

## Playtest

The Playtest Checklist in the task file is still pending on the user.
