# Completion Report — Spec 008: Tactical Combat on the Map

- **Spec:** `tooling/agent-harness/specs/spec-008-tactical-combat.md`
- **Mode:** `full`
- **Status:** `Complete`
- **Date:** 2026-12-30

## Delivered
- Fights on the exploration map with fixed encounters, movement, action and bonus action, Dash, Disengage, opportunity attacks, line of sight, cover, elevation, and the close-range penalty.
- Downed creatures and bonus-action revival; mortal civilians; the recruitable merchant; coward behavior.
- Computer control for enemies and allies; combat HUD; training on a separate practice map.
- Removed the distance-free combat screen, its API, and the random encounter groups.

## Reviews
- `tooling/agent-harness/qa/qa-task-017-encounter-data.md` — Pass
- `tooling/agent-harness/qa/qa-task-018-sight-and-reach.md` — Pass
- `tooling/agent-harness/qa/qa-task-019-turn-engine.md` — Pass
- `tooling/agent-harness/qa/qa-task-020-battle-integration.md` — Pass
- `tooling/agent-harness/qa/qa-task-021-combat-hud.md` — Pass
- `tooling/agent-harness/qa/qa-task-022-combat-flow.md` — Pass
- `tooling/agent-harness/audits/audit-spec-008-tactical-combat.md` — Pass

The task-022 review found that a dead merchant could be recruited again; it was fixed and re-reviewed.

## Verification
| Check | Status |
| --- | --- |
| `python -m pytest` | **Verified** — 521 passed |
| No `pygame` import in `core/` or `data_loader/` | **Verified** |
| Headless playthrough of the fights and flow | **Verified** |
| Look, pacing, input feel, balance | **User Playtest Needed** — consolidated checklist in `tooling/agent-harness/tasks/task-022-combat-flow.md` |

## Known Limitations
- Looking around during a fight needs WASD or the arrows; long-range targets can start off screen or behind panels.
- Any step out of a tile next to an enemy provokes, even if the mover stays adjacent.
- After the merchant dies, the tavern text still mentions him; `merchant_recruited` carries over to a restarted journey.
- A surrendered goblin is drawn back at its original post during the surrender dialogue.
- `crypt_patrol` is unused and the `goblin_ambush` description still mentions vermin.
