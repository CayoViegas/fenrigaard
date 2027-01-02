"""A fight on an explored map: deployment, computer-controlled turns, and the aftermath."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from fenrigaard.core.exploration import ExplorationState
from fenrigaard.core.grid import GridMap, Position
from fenrigaard.core.maps import Behavior, EncounterDef, MapData
from fenrigaard.core.models import (
    ActionType,
    Combatant,
    CombatEvent,
    CombatOutcome,
    EnemyTemplate,
    GameData,
)
from fenrigaard.core.party import CampaignState
from fenrigaard.core.pathfinding import Move, chebyshev, step_cost
from fenrigaard.core.turns import (
    Battle,
    Unit,
    active,
    dash,
    end_turn,
    move,
    perform_action,
    reachable,
    remove_creature,
    start_battle,
    target_error,
    valid_targets,
)

# Kinds of `ComputerStep`.
MOVE = "move"
ACTION = "action"
DASH = "dash"
LEAVE = "leave"

_ANY_DISTANCE = 10_000


@dataclass
class MapBattle:
    """A fight and what is needed to hand its map back to exploration.

    Creatures are keyed by combatant id. `npc_ids` links those that are map NPCs, and
    `civilians` maps each bystander to the participant id its death is recorded under.
    """

    battle: Battle
    state: ExplorationState
    encounter: EncounterDef
    leader_id: str
    exits: tuple[Position, ...]
    npc_ids: dict[str, str]
    npc_homes: dict[str, Position]
    civilians: dict[str, str]
    immortals: frozenset[str]


@dataclass(frozen=True)
class ComputerStep:
    """One thing a computer-controlled creature did, for the presentation to animate.

    A move has the tile it `start`ed on and the tiles walked in `path`.
    """

    kind: str
    actor_id: str
    start: Position | None = None
    path: tuple[Position, ...] = ()
    events: tuple[CombatEvent, ...] = ()


@dataclass(frozen=True)
class BattleAftermath:
    """What a finished fight left behind: the participant ids of the civilians who died."""

    died: tuple[str, ...] = ()


def death_flag(participant_id: str) -> str:
    """Story flag recording that a bystander died."""
    return f"died_{participant_id}"


def is_death_flag(flag: str) -> bool:
    return flag.startswith(death_flag(""))


# -- deployment -----------------------------------------------------------------


def start_map_battle(
    state: ExplorationState,
    map_data: MapData,
    encounter_id: str,
    campaign: CampaignState,
    data: GameData,
    rng: random.Random,
) -> MapBattle:
    """Start the map's encounter around the leader, on the live grid of `state`.

    `map_data` is the authored map of `state`. Until `finish_map_battle`, the grid holds
    combatant ids for everyone taking part.
    """
    encounter = next((e for e in map_data.encounters if e.id == encounter_id), None)
    if encounter is None:
        raise ValueError(f"Map '{map_data.id}' has no encounter '{encounter_id}'.")
    party = campaign.prepare_combat_party()
    leader_id = campaign.player.id
    npcs = {npc.id: npc for npc in map_data.npcs}
    present = state.npc_positions
    participants = [
        p
        for p in encounter.participants
        if death_flag(p.id) not in campaign.story_flags
        and (p.required_flag is None or p.required_flag in campaign.story_flags)
        and (p.npc_id is None or p.npc_id in present)
    ]

    npc_homes: dict[str, Position] = {}
    for member in (*encounter.enemies, *participants):
        if member.npc_id in present:
            npc_homes[member.npc_id] = state.lift_npc(member.npc_id)
    leader_position = state.leader_position
    state.leave()

    grid = state.grid
    taken = {leader_position, *npc_homes.values()}
    units: list[Unit] = []
    npc_ids: dict[str, str] = {}

    def add(combatant: Combatant, position: Position, **traits: bool) -> None:
        taken.add(position)
        units.append(Unit(combatant, position, **traits))

    def stand(npc_id: str | None, position: Position | None) -> Position:
        if npc_id in npc_homes:
            return npc_homes[npc_id]
        return _free_tile(grid, position or npcs[npc_id].position, taken)

    templates = [data.enemies[e.enemy_id] for e in encounter.enemies]
    for index, (placement, template) in enumerate(zip(encounter.enemies, templates), start=1):
        name = template.name
        if templates.count(template) > 1:
            name = f"{name} {templates[:index].count(template)}"
        enemy = _combatant(f"enemy_{index}", name, "enemy", template)
        if placement.npc_id is not None:
            npc_ids[enemy.id] = placement.npc_id
        add(enemy, stand(placement.npc_id, placement.position))

    civilians: dict[str, str] = {}
    immortals: set[str] = set()
    for participant in participants:
        template = data.allies[participant.creature_id]
        npc = npcs.get(participant.npc_id)
        ally = _combatant(
            f"ally_{participant.id}", npc.name if npc else template.name, "ally", template
        )
        civilians[ally.id] = participant.id
        if npc is not None:
            npc_ids[ally.id] = npc.id
            if npc.immortal:
                immortals.add(ally.id)
        add(
            ally,
            stand(participant.npc_id, participant.position),
            fights=participant.behavior is not Behavior.COWARD,
        )

    blocked = taken - {leader_position}
    for member in party:
        if member.id == leader_id:
            add(member, leader_position)
    for member in party:
        if member.id != leader_id:
            add(member, _free_tile(grid, leader_position, taken, blocked))

    surrender = data.encounters[encounter_id].surrender_enemy_id
    return MapBattle(
        battle=start_battle(grid, units, data, rng, surrender_enemy_id=surrender),
        state=state,
        encounter=encounter,
        leader_id=leader_id,
        exits=tuple(e.position for e in map_data.exits),
        npc_ids=npc_ids,
        npc_homes=npc_homes,
        civilians=civilians,
        immortals=frozenset(immortals),
    )


def _combatant(cid: str, name: str, team: str, template: EnemyTemplate) -> Combatant:
    return Combatant(
        id=cid,
        name=name,
        team=team,
        sprite_id=template.sprite_id,
        max_hp=template.max_hp,
        hp=template.max_hp,
        ac=template.ac,
        abilities=template.abilities,
        action_ids=template.action_ids,
        attack_bonus=template.attack_bonus,
        template_id=template.id,
    )


def _free_tile(
    grid: GridMap, origin: Position, taken: set[Position], blocked: set[Position] = frozenset()
) -> Position:
    """The first unclaimed tile found walking outward from `origin`.

    The walk does not go through occupants or `blocked` tiles, unless that leaves no room.
    """

    def search(passable: Callable[[Position], bool]) -> Position | None:
        frontier, seen = [origin], {origin}
        for x, y in frontier:  # Breadth-first: the list grows while it is walked.
            if (x, y) not in taken and grid.tile((x, y)).occupant is None:
                return (x, y)
            for dx, dy in (
                (0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1)
            ):
                neighbor = (x + dx, y + dy)
                if (
                    neighbor not in seen
                    and step_cost(grid, (x, y), neighbor) is not None
                    and passable(neighbor)
                ):
                    seen.add(neighbor)
                    frontier.append(neighbor)
        return None

    found = search(lambda p: p not in blocked and grid.tile(p).occupant is None)
    found = found or search(lambda p: True)
    if found is None:
        raise ValueError(f"No free tile near {origin}.")
    return found


# -- computer control -------------------------------------------------------------


def is_computer_controlled(map_battle: MapBattle) -> bool:
    """Whether the active creature is an enemy or a bystander."""
    return active(map_battle.battle).team != "party"


def computer_turn(map_battle: MapBattle, rng: random.Random) -> Iterator[ComputerStep]:
    """Play the active creature's whole turn, yielding each step right after it happens.

    The caller must exhaust the iterator: the turn is passed on after the last step.
    """
    battle = map_battle.battle
    if battle.combat.outcome is not CombatOutcome.ONGOING or not is_computer_controlled(
        map_battle
    ):
        raise ValueError("There is no computer-controlled turn to play.")
    actor = active(battle)
    if actor.id in battle.non_combatants:
        yield from _flee(map_battle, actor, rng)
    else:
        yield from _fight(battle, actor, rng)
    if _still_acting(battle, actor):
        end_turn(battle)


def _still_acting(battle: Battle, actor: Combatant) -> bool:
    return (
        battle.combat.outcome is CombatOutcome.ONGOING
        and active(battle) is actor
        and actor.is_alive
    )


def _fight(battle: Battle, actor: Combatant, rng: random.Random) -> Iterator[ComputerStep]:
    """Attack the closest target reachable this turn, or else close in on the closest one."""
    attacks = [
        action_id
        for action_id in actor.action_ids
        if battle.data.actions[action_id].action_type is ActionType.ATTACK
    ]
    here = battle.positions[actor.id]
    tiles = reachable(battle)
    options = [
        ((chebyshev(here, battle.positions[target.id]), cost, rank, order), origin, action_id,
         target.id)
        for origin, cost in [(here, 0), *((p, m.cost) for p, m in tiles.items())]
        for rank, action_id in enumerate(attacks)
        for order, target in enumerate(valid_targets(battle, action_id, origin))
    ]
    if not options:
        destination = _approach(battle, actor, attacks, tiles)
        if destination is not None:
            yield _walk(battle, actor, destination, rng)
        return

    _, origin, action_id, target_id = min(options)
    if origin != here:
        yield _walk(battle, actor, origin, rng)
    if _still_acting(battle, actor) and target_error(battle, action_id, target_id) is None:
        events = perform_action(battle, action_id, target_id, rng)
        yield ComputerStep(ACTION, actor.id, events=tuple(events))


def _approach(
    battle: Battle, actor: Combatant, attacks: list[str], tiles: dict[Position, Move]
) -> Position | None:
    """Where to go this turn to get an attack on the target that is quickest to reach."""
    plan = reachable(battle, _ANY_DISTANCE)
    for position, route in sorted(plan.items(), key=lambda item: (item[1].cost, item[0])):
        if any(valid_targets(battle, action_id, position) for action_id in attacks):
            return _furthest(route, tiles)

    # Every way in is blocked: get as close as possible.
    foes = [
        battle.positions[c.id]
        for c in battle.combat.combatants.values()
        if c.id in battle.positions and c.is_alive and (c.team == "enemy") != (actor.team == "enemy")
    ]
    return _best_tile(
        battle, actor, tiles, lambda p: min((chebyshev(p, foe) for foe in foes), default=0)
    )


def _flee(map_battle: MapBattle, actor: Combatant, rng: random.Random) -> Iterator[ComputerStep]:
    """Head for the closest exit, dashing, and leave; without exits, back away."""
    battle = map_battle.battle
    for dashed in (False, True):
        if battle.positions[actor.id] in map_battle.exits:
            break
        if dashed:
            if not map_battle.exits or battle.turn.action_used:
                return
            yield ComputerStep(DASH, actor.id, events=tuple(dash(battle)))
        destination = _escape_tile(map_battle, actor)
        if destination is not None:
            yield _walk(battle, actor, destination, rng)
            if not _still_acting(battle, actor):
                return

    position = battle.positions[actor.id]
    if position in map_battle.exits:
        remove_creature(battle, actor.id)
        yield ComputerStep(LEAVE, actor.id, start=position)


def _escape_tile(map_battle: MapBattle, actor: Combatant) -> Position | None:
    battle = map_battle.battle
    tiles = reachable(battle)
    exits = map_battle.exits
    if exits:
        plan = reachable(battle, _ANY_DISTANCE)
        open_exits = [plan[p] for p in exits if p in plan]
        if open_exits:
            return _furthest(min(open_exits, key=lambda route: route.cost), tiles)
        return _best_tile(battle, actor, tiles, lambda p: min(chebyshev(p, e) for e in exits))
    foes = [
        battle.positions[c.id]
        for c in battle.combat.combatants.values()
        if c.team == "enemy" and c.id in battle.positions
    ]
    return _best_tile(battle, actor, tiles, lambda p: -min(chebyshev(p, foe) for foe in foes))


def _furthest(route: Move, tiles: dict[Position, Move]) -> Position | None:
    """The last tile of a longer route that can be ended on this turn."""
    return next((p for p in reversed(route.path) if p in tiles), None)


def _best_tile(
    battle: Battle,
    actor: Combatant,
    tiles: dict[Position, Move],
    score: Callable[[Position], int],
) -> Position | None:
    """The reachable tile with the lowest score, if it beats staying put."""
    if not tiles:
        return None
    best = min(tiles, key=lambda p: (score(p), tiles[p].cost, p))
    return best if score(best) < score(battle.positions[actor.id]) else None


def _walk(
    battle: Battle, actor: Combatant, destination: Position, rng: random.Random
) -> ComputerStep:
    start = battle.positions[actor.id]
    result = move(battle, destination, rng)
    return ComputerStep(MOVE, actor.id, start, result.path, result.events)


# -- aftermath --------------------------------------------------------------------


def finish_map_battle(map_battle: MapBattle, campaign: CampaignState) -> BattleAftermath:
    """Hand the map back to exploration and record the result in the campaign.

    The leader stays on its final tile, companions and fight-only creatures disappear,
    and NPCs return to their tiles. Downed heroes get up with 1 HP. After a victory, a
    civilian still down is dead unless immortal.
    """
    battle, state = map_battle.battle, map_battle.state
    combat = battle.combat
    if combat.outcome is CombatOutcome.ONGOING:
        raise ValueError("The fight is still going on.")

    for position in battle.positions.values():
        battle.grid.remove(position)
    state.enter(battle.positions[map_battle.leader_id])

    died: list[str] = []
    if combat.outcome is CombatOutcome.VICTORY:
        for cid, participant_id in map_battle.civilians.items():
            if combat.combatants[cid].is_alive or cid in map_battle.immortals:
                continue
            died.append(participant_id)
            campaign.story_flags.add(death_flag(participant_id))
            if cid in map_battle.npc_ids:
                state.fallen_npcs.add(map_battle.npc_ids[cid])

    for npc_id, home in map_battle.npc_homes.items():
        state.put_npc(npc_id, home)
    state.remove_hidden_npcs()
    campaign.apply_combat_results(combat)
    return BattleAftermath(tuple(died))
