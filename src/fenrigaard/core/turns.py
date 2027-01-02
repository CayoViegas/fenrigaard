"""Turn engine for combat on the map: movement, action economy, reactions, and downed creatures.

Teams are `party`, `ally`, and `enemy`; the first two are friends and both are hostile to
enemies. A creature at 0 HP is down: a friend stays on its tile, can be passed through by
anyone, and can be revived or healed, while an enemy leaves the grid.
"""

from __future__ import annotations

import random
from collections.abc import Iterable
from dataclasses import dataclass, field, replace

from fenrigaard.core.combat import (
    get_active_combatant,
    resolve_action,
    start_combat,
    update_outcome,
)
from fenrigaard.core.grid import GridMap, Position
from fenrigaard.core.models import (
    Action,
    ActionCost,
    ActionType,
    Combatant,
    CombatEvent,
    CombatOutcome,
    CombatState,
    GameData,
    TargetSide,
)
from fenrigaard.core.pathfinding import Move, chebyshev, reachable_tiles
from fenrigaard.core.sight import (
    elevation_modifier,
    has_half_cover,
    has_line_of_sight,
    in_range,
    melee_reaches,
)

BASE_MOVEMENT = 6
HALF_COVER_AC = 2
ADJACENT_HOSTILE_PENALTY = -1
REVIVE_HP = 1


@dataclass(frozen=True)
class Unit:
    """A creature entering a battle.

    One that does not fight only moves: no actions and no opportunity attacks. One that
    is not targetable cannot be attacked by enemies.
    """

    combatant: Combatant
    position: Position
    fights: bool = True
    targetable: bool = True


@dataclass
class Turn:
    """What the active creature has left."""

    movement_left: int = BASE_MOVEMENT
    action_used: bool = False
    bonus_used: bool = False
    disengaged: bool = False


@dataclass
class Battle:
    """A fight on a grid. `positions` holds every creature still on the map."""

    combat: CombatState
    grid: GridMap
    data: GameData
    positions: dict[str, Position]
    non_combatants: frozenset[str] = frozenset()
    untargetable: frozenset[str] = frozenset()
    turn: Turn = field(default_factory=Turn)
    reacted: set[str] = field(default_factory=set)
    """Who already made an opportunity attack this round."""
    gone: set[str] = field(default_factory=set)
    """Who left the map during the fight."""


@dataclass(frozen=True)
class MoveResult:
    """The tiles walked (start excluded) and what happened on the way.

    A creature struck down while passing through a friend ends on the last free tile, so
    `Battle.positions` is where it is, not necessarily the last tile of `path`.
    """

    path: tuple[Position, ...]
    events: tuple[CombatEvent, ...]


def start_battle(
    grid: GridMap,
    units: Iterable[Unit],
    data: GameData,
    rng: random.Random,
    surrender_enemy_id: str | None = None,
) -> Battle:
    """Place the units on the grid, roll initiative, and open the first turn."""
    units = tuple(units)
    combat = start_combat(
        [u.combatant for u in units if u.combatant.team != "enemy"],
        [u.combatant for u in units if u.combatant.team == "enemy"],
        data,
        rng,
        surrender_enemy_id=surrender_enemy_id,
    )
    battle = Battle(
        combat=combat,
        grid=grid,
        data=data,
        positions={},
        non_combatants=frozenset(u.combatant.id for u in units if not u.fights),
        untargetable=frozenset(u.combatant.id for u in units if not u.targetable),
    )
    for unit in units:
        grid.place(unit.combatant.id, unit.position)
        battle.positions[unit.combatant.id] = unit.position
    return battle


def active(battle: Battle) -> Combatant:
    """The creature whose turn it is."""
    return get_active_combatant(battle.combat)


def is_hostile(a: Combatant, b: Combatant) -> bool:
    return (a.team == "enemy") != (b.team == "enemy")


def reachable(battle: Battle, budget: int | None = None) -> dict[Position, Move]:
    """Every tile the active creature can end its move on.

    `budget` defaults to the movement it has left; a larger one plans beyond this turn.
    """
    actor = active(battle)

    def can_pass(occupant_id: str) -> bool:
        other = battle.combat.combatants.get(occupant_id)
        return other is not None and (not other.is_alive or not is_hostile(actor, other))

    if budget is None:
        budget = battle.turn.movement_left
    return reachable_tiles(battle.grid, battle.positions[actor.id], budget, can_pass)


def move(battle: Battle, destination: Position, rng: random.Random) -> MoveResult:
    """Walk the active creature to `destination`, taking opportunity attacks on the way."""
    _require_ongoing(battle)
    actor = active(battle)
    route = reachable(battle).get(destination)
    if route is None:
        raise ValueError(f"{actor.name} cannot reach {destination} this turn.")

    start = battle.positions[actor.id]
    battle.grid.remove(start)
    walked: list[Position] = []
    events: list[CombatEvent] = []
    resting = start
    for step in route.path:
        if not battle.turn.disengaged:
            events += _opportunity_attacks(battle, actor, rng)
            if not actor.is_alive or battle.combat.outcome is not CombatOutcome.ONGOING:
                break
        battle.positions[actor.id] = step
        walked.append(step)
        if battle.grid.tile(step).occupant is None:
            resting = step

    if len(walked) == len(route.path):
        battle.turn.movement_left -= route.cost
    battle.positions[actor.id] = resting
    battle.grid.place(actor.id, resting)
    _after_events(battle, events)
    return MoveResult(tuple(walked), tuple(events))


def provoking_steps(battle: Battle, destination: Position) -> tuple[Position, ...]:
    """The tiles of the route to `destination` where leaving would draw an attack.

    A preview: nothing is rolled or changed. Each attacker is counted once.
    """
    route = reachable(battle).get(destination)
    if route is None or battle.turn.disengaged:
        return ()
    mover = active(battle)
    reacted = set(battle.reacted)
    provoking: list[Position] = []
    for leaving in (battle.positions[mover.id], *route.path[:-1]):
        strikers = {
            cid
            for cid in battle.combat.turn_order
            if cid not in reacted and _strike_against(battle, cid, mover, leaving)
        }
        if strikers:
            provoking.append(leaving)
            reacted |= strikers
    return tuple(provoking)


def action_error(battle: Battle, action_id: str) -> str | None:
    """Why the active creature cannot use this action now, or None."""
    actor = active(battle)
    if battle.combat.outcome is not CombatOutcome.ONGOING:
        return "The fight is over."
    if action_id not in actor.action_ids or action_id not in battle.data.actions:
        return f"{actor.name} does not have the action '{action_id}'."
    return _cost_error(battle, battle.data.actions[action_id].cost)


def target_error(
    battle: Battle, action_id: str, target_id: str, origin: Position | None = None
) -> str | None:
    """Why the active creature cannot use the action on this target, or None.

    `origin` asks the question as if the creature stood there. The action economy is not
    checked here; see `action_error`.
    """
    actor = active(battle)
    action = battle.data.actions[action_id]
    if target_id not in battle.positions:
        return "That creature is not in the fight."
    target = battle.combat.combatants[target_id]
    if action.target_side is TargetSide.SELF:
        return None if target is actor else f"{action.name} only affects its user."
    if action.target_side is TargetSide.ALLY:
        if is_hostile(actor, target):
            return f"{target.name} is not an ally."
        if target is actor:
            return None
    else:
        if not is_hostile(actor, target):
            return f"{target.name} is not an enemy."
        if not target.is_alive:
            return f"{target.name} is down."
        if actor.team == "enemy" and target_id in battle.untargetable:
            return f"{target.name} cannot be attacked."

    here = origin or battle.positions[actor.id]
    there = battle.positions[target_id]
    if action.range <= 1:
        if not melee_reaches(battle.grid, here, there):
            return f"{target.name} is out of reach."
    elif not in_range(here, there, action.range):
        return (
            f"{target.name} is out of range "
            f"({chebyshev(here, there)} tiles, range {action.range})."
        )
    elif not has_line_of_sight(battle.grid, here, there):
        return f"No line of sight to {target.name}."
    return None


def valid_targets(
    battle: Battle, action_id: str, origin: Position | None = None
) -> list[Combatant]:
    """Legal targets of the action, in turn order."""
    return [
        battle.combat.combatants[cid]
        for cid in battle.combat.turn_order
        if target_error(battle, action_id, cid, origin) is None
    ]


def perform_action(
    battle: Battle, action_id: str, target_id: str, rng: random.Random
) -> list[CombatEvent]:
    """Use an action or bonus action. The turn goes on until `end_turn`."""
    error = action_error(battle, action_id) or target_error(battle, action_id, target_id)
    if error is not None:
        raise ValueError(error)
    action = battle.data.actions[action_id]
    target = battle.combat.combatants[target_id]
    events = _resolve(battle, active(battle), target, action, rng)
    _spend(battle, action.cost)
    _after_events(battle, events)
    return events


def dash(battle: Battle) -> list[CombatEvent]:
    """Spend the action to add the base movement again."""
    actor = _spend_action(battle)
    battle.turn.movement_left += BASE_MOVEMENT
    return _record(battle, "dash", f"{actor.name} dashes.", actor.id)


def disengage(battle: Battle) -> list[CombatEvent]:
    """Spend the action to move without provoking for the rest of the turn."""
    actor = _spend_action(battle)
    battle.turn.disengaged = True
    return _record(battle, "disengage", f"{actor.name} disengages.", actor.id)


def revive_error(battle: Battle, target_id: str) -> str | None:
    """Why the active creature cannot get this one back up, or None."""
    actor = active(battle)
    if battle.combat.outcome is not CombatOutcome.ONGOING:
        return "The fight is over."
    error = _cost_error(battle, ActionCost.BONUS)
    if error is not None:
        return error
    if target_id not in battle.positions:
        return "That creature is not in the fight."
    target = battle.combat.combatants[target_id]
    if is_hostile(actor, target) or target.is_alive:
        return f"{target.name} is not a downed ally."
    if not melee_reaches(battle.grid, battle.positions[actor.id], battle.positions[target_id]):
        return f"{target.name} is out of reach."
    return None


def revive(battle: Battle, target_id: str) -> list[CombatEvent]:
    """Spend the bonus action to bring an adjacent downed friend back with 1 HP."""
    error = revive_error(battle, target_id)
    if error is not None:
        raise ValueError(error)
    actor, target = active(battle), battle.combat.combatants[target_id]
    target.hp = REVIVE_HP
    _spend(battle, ActionCost.BONUS)
    message = f"{actor.name} gets {target.name} back up with {REVIVE_HP} HP."
    return _record(battle, "revive", message, actor.id, target.id)


def end_turn(battle: Battle) -> None:
    """Pass the turn to the next creature that is standing and still on the map."""
    _require_ongoing(battle)
    combat = battle.combat
    for _ in combat.turn_order:
        combat.current_turn_index = (combat.current_turn_index + 1) % len(combat.turn_order)
        if combat.current_turn_index == 0:
            combat.round_number += 1
            battle.reacted.clear()
        actor = active(battle)
        if actor.is_alive and actor.id not in battle.gone:
            actor.temp_ac_bonus = 0
            break
    battle.turn = Turn()


def remove_creature(battle: Battle, creature_id: str) -> None:
    """Take a creature that fled off the map and out of the turn order."""
    was_active = active(battle).id == creature_id
    battle.grid.remove(battle.positions.pop(creature_id))
    battle.gone.add(creature_id)
    if was_active and battle.combat.outcome is CombatOutcome.ONGOING:
        end_turn(battle)


def _require_ongoing(battle: Battle) -> None:
    if battle.combat.outcome is not CombatOutcome.ONGOING:
        raise ValueError(f"The fight already ended with {battle.combat.outcome.value}.")


def _cost_error(battle: Battle, cost: ActionCost) -> str | None:
    actor = active(battle)
    if actor.id in battle.non_combatants:
        return f"{actor.name} is not fighting."
    if cost is ActionCost.ACTION and battle.turn.action_used:
        return "The action was already used this turn."
    if cost is ActionCost.BONUS and battle.turn.bonus_used:
        return "The bonus action was already used this turn."
    return None


def _spend(battle: Battle, cost: ActionCost) -> None:
    if cost is ActionCost.ACTION:
        battle.turn.action_used = True
    else:
        battle.turn.bonus_used = True


def _spend_action(battle: Battle) -> Combatant:
    """Pay for Dash or Disengage, which even a creature that does not fight may use."""
    _require_ongoing(battle)
    if battle.turn.action_used:
        raise ValueError("The action was already used this turn.")
    _spend(battle, ActionCost.ACTION)
    return active(battle)


def _record(
    battle: Battle, event_type: str, message: str, actor_id: str, target_id: str | None = None
) -> list[CombatEvent]:
    event = CombatEvent(
        round_number=battle.combat.round_number,
        event_type=event_type,
        message=message,
        actor_id=actor_id,
        target_id=target_id or actor_id,
    )
    battle.combat.log.append(event)
    return [event]


def _adjacent_hostile(battle: Battle, actor: Combatant) -> bool:
    here = battle.positions[actor.id]
    return any(
        other.is_alive
        and is_hostile(actor, other)
        and melee_reaches(battle.grid, battle.positions[other.id], here)
        for other in (battle.combat.combatants[cid] for cid in battle.positions)
    )


def _resolve(
    battle: Battle,
    actor: Combatant,
    target: Combatant,
    action: Action,
    rng: random.Random,
) -> list[CombatEvent]:
    """Apply the positional modifiers and roll the action."""
    attack_modifier = ac_modifier = 0
    notes: list[str] = []
    if action.action_type is ActionType.ATTACK and not action.auto_hit:
        here, there = battle.positions[actor.id], battle.positions[target.id]
        attack_modifier = elevation_modifier(battle.grid, here, there)
        if attack_modifier:
            notes.append("high ground" if attack_modifier > 0 else "low ground")
        if action.range > 1:
            if _adjacent_hostile(battle, actor):
                attack_modifier += ADJACENT_HOSTILE_PENALTY
                notes.append("enemy adjacent")
            if has_half_cover(battle.grid, here, there):
                ac_modifier = HALF_COVER_AC
                notes.append("half cover")
    return resolve_action(
        battle.combat,
        actor,
        target,
        action,
        rng,
        attack_modifier=attack_modifier,
        ac_modifier=ac_modifier,
        notes=tuple(notes),
    )


def _melee_attack(battle: Battle, creature: Combatant) -> Action | None:
    for action_id in creature.action_ids:
        action = battle.data.actions[action_id]
        if action.action_type is ActionType.ATTACK and action.range <= 1:
            return action
    return None


def _strike_against(
    battle: Battle, attacker_id: str, mover: Combatant, leaving: Position
) -> Action | None:
    """The attack this creature would make as `mover` leaves a tile, reactions aside."""
    attacker = battle.combat.combatants[attacker_id]
    if (
        attacker_id not in battle.positions
        or not attacker.is_alive
        or not is_hostile(attacker, mover)
        or attacker_id in battle.non_combatants
        or (attacker.team == "enemy" and mover.id in battle.untargetable)
        or not melee_reaches(battle.grid, battle.positions[attacker_id], leaving)
    ):
        return None
    return _melee_attack(battle, attacker)


def _opportunity_attacks(
    battle: Battle, mover: Combatant, rng: random.Random
) -> list[CombatEvent]:
    """Strikes against `mover` as it leaves its current tile."""
    leaving = battle.positions[mover.id]
    events: list[CombatEvent] = []
    for cid in battle.combat.turn_order:
        if not mover.is_alive or battle.combat.outcome is not CombatOutcome.ONGOING:
            break
        if cid in battle.reacted:
            continue
        action = _strike_against(battle, cid, mover, leaving)
        if action is None:
            continue
        attacker = battle.combat.combatants[cid]
        battle.reacted.add(cid)
        warning = CombatEvent(
            round_number=battle.combat.round_number,
            event_type="opportunity_attack",
            message=f"{attacker.name} strikes as {mover.name} moves away!",
            actor_id=cid,
            target_id=mover.id,
            action_id=action.id,
        )
        strike = [warning, *_resolve(battle, attacker, mover, action, rng)]
        events += [replace(event, position=leaving) for event in strike]
    return events


def _after_events(battle: Battle, events: list[CombatEvent]) -> None:
    """Clear the fallen, check whether the fight ended, and log."""
    combat = battle.combat
    for cid, position in list(battle.positions.items()):
        creature = combat.combatants[cid]
        if creature.is_alive:
            continue
        creature.temp_ac_bonus = 0
        if creature.team == "enemy":
            battle.grid.remove(position)
            del battle.positions[cid]
    if events:
        update_outcome(combat, events)
    combat.log.extend(events)
    if combat.outcome is CombatOutcome.ONGOING and not active(battle).is_alive:
        end_turn(battle)
