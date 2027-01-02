"""Tests for fights started from a map: deployment, computer control, and aftermath."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.battle import (
    LEAVE,
    MOVE,
    computer_turn,
    finish_map_battle,
    is_computer_controlled,
    start_map_battle,
)
from fenrigaard.core.events import EventSession, resolve_choice
from fenrigaard.core.exploration import ExplorationState
from fenrigaard.core.grid import GridMap, Position, Tile
from fenrigaard.core.maps import (
    Behavior,
    EncounterDef,
    EnemyPlacement,
    ExitDef,
    MapData,
    NpcDef,
    ParticipantDef,
)
from fenrigaard.core.models import CombatOutcome, GameData
from fenrigaard.core.party import CampaignState, create_campaign
from fenrigaard.core.pathfinding import chebyshev
from fenrigaard.core.turns import active
from fenrigaard.core.world import WorldState
from fenrigaard.data_loader.loader import load_game_data
from fenrigaard.data_loader.map_loader import load_maps

REAL_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def data() -> GameData:
    return load_game_data(REAL_DATA_DIR)


@pytest.fixture(scope="module")
def maps(data: GameData) -> dict[str, MapData]:
    return load_maps(REAL_DATA_DIR, data.events, data)


@pytest.fixture
def campaign(data: GameData) -> CampaignState:
    hero = create_campaign_player(data)
    return create_campaign(hero, data)


def create_campaign_player(data: GameData):
    from fenrigaard.core.character_creation import build_companion_combatant

    template = next(t for t in data.companions.values() if t.class_id == "fighter")
    hero = build_companion_combatant(template, data)
    hero.id = "hero"
    return hero


def npc(npc_id: str, position: Position, **fields) -> NpcDef:
    return NpcDef(
        id=npc_id,
        name=npc_id.title(),
        sprite_id=npc_id,
        position=position,
        waypoints=(),
        message="Hi.",
        **fields,
    )


def make_map(
    *enemies: EnemyPlacement,
    participants: tuple[ParticipantDef, ...] = (),
    npcs: tuple[NpcDef, ...] = (),
    spawn: Position = (2, 2),
    size: tuple[int, int] = (12, 8),
    walls: tuple[Position, ...] = (),
    exits: tuple[ExitDef, ...] = (),
) -> MapData:
    grid = GridMap([[Tile() for _ in range(size[0])] for _ in range(size[1])])
    for position in walls:
        grid.tile(position).is_walkable = False
        grid.tile(position).blocks_vision = True
    return MapData(
        id="field",
        name="Field",
        grid=grid,
        spawn=spawn,
        npcs=npcs,
        triggers=(),
        exits=exits,
        encounters=(EncounterDef("goblin_ambush", enemies, participants),),
    )


def goblin(position: Position | None = None, npc_id: str | None = None) -> EnemyPlacement:
    return EnemyPlacement("goblin", npc_id, position)


def helper(position: Position) -> ParticipantDef:
    return ParticipantDef("merchant", "merchant", Behavior.HELPER, None, position, "recruited")


def coward(position: Position | None = None, npc_id: str | None = None) -> ParticipantDef:
    return ParticipantDef(
        npc_id or "merchant", "merchant", Behavior.COWARD, npc_id, position, None
    )


def start(map_data: MapData, campaign: CampaignState, data: GameData, seed: int = 1):
    import copy

    state = ExplorationState(copy.deepcopy(map_data))
    mb = start_map_battle(state, map_data, "goblin_ambush", campaign, data, random.Random(seed))
    return state, mb


def make_active(mb, creature_id: str) -> None:
    mb.battle.combat.current_turn_index = mb.battle.combat.turn_order.index(creature_id)


def enemy_ids(mb) -> list[str]:
    return [c.id for c in mb.battle.combat.combatants.values() if c.team == "enemy"]


def fell(mb, *creature_ids: str) -> None:
    for cid in creature_ids:
        mb.battle.combat.combatants[cid].hp = 0


def win(mb) -> None:
    """Every enemy falls, as the engine would leave them: off the grid."""
    for cid in enemy_ids(mb):
        fell(mb, cid)
        mb.battle.grid.remove(mb.battle.positions.pop(cid))
    mb.battle.combat.outcome = CombatOutcome.VICTORY


# -- deployment ---------------------------------------------------------------


def test_companions_take_the_closest_free_tiles_around_the_leader(data, campaign) -> None:
    _, mb = start(make_map(goblin((10, 5))), campaign, data)

    positions = mb.battle.positions
    assert positions["hero"] == (2, 2)
    companions = [m.id for m in campaign.active_party if m.id != "hero"]
    assert len(companions) == 3
    assert all(chebyshev((2, 2), positions[cid]) == 1 for cid in companions)


def test_companions_are_placed_only_where_the_leader_can_walk(data, campaign) -> None:
    # The leader is at the end of a one-tile corridor: the column x=3 is across a wall.
    walls = tuple((x, 1) for x in range(0, 8)) + tuple((x, 3) for x in range(0, 8))
    _, mb = start(make_map(goblin((10, 5)), spawn=(0, 2), walls=walls), campaign, data)

    taken = sorted(mb.battle.positions[m.id] for m in campaign.active_party)
    assert taken == [(0, 2), (1, 2), (2, 2), (3, 2)]


def test_enemy_tied_to_an_npc_uses_where_the_npc_stands_now(data, campaign) -> None:
    map_data = make_map(goblin(npc_id="lookout"), npcs=(npc("lookout", (8, 2)),))
    state = ExplorationState(map_data)
    state.grid.move((8, 2), (7, 3))
    state._npc_positions["lookout"] = (7, 3)

    mb = start_map_battle(state, map_data, "goblin_ambush", campaign, data, random.Random(1))

    cid = enemy_ids(mb)[0]
    assert mb.battle.positions[cid] == (7, 3)
    assert mb.npc_ids[cid] == "lookout"
    assert state.grid.tile((7, 3)).occupant == cid


def test_a_fixed_tile_under_the_leader_moves_the_enemy_beside_it(data, campaign) -> None:
    _, mb = start(make_map(goblin((2, 2))), campaign, data)

    assert mb.battle.positions["hero"] == (2, 2)
    assert chebyshev(mb.battle.positions[enemy_ids(mb)[0]], (2, 2)) == 1


def test_bystanders_not_listed_stay_on_their_tile(data, campaign) -> None:
    state, mb = start(make_map(goblin((9, 5)), npcs=(npc("sage", (6, 6)),)), campaign, data)

    assert state.grid.tile((6, 6)).occupant == "npc:sage"
    assert "sage" not in mb.npc_ids.values()


def test_helper_joins_only_with_its_story_flag(data, campaign) -> None:
    map_data = make_map(goblin((9, 5)), participants=(helper((5, 5)),))
    _, without = start(map_data, campaign, data)
    assert not any(c.team == "ally" for c in without.battle.combat.combatants.values())

    campaign.story_flags.add("recruited")
    _, mb = start(map_data, campaign, data)
    allies = [c for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    assert [mb.battle.positions[a.id] for a in allies] == [(5, 5)]
    assert allies[0].id not in mb.battle.non_combatants


def test_a_coward_joins_without_fighting(data, campaign) -> None:
    _, mb = start(make_map(goblin((9, 5)), participants=(coward((5, 5)),)), campaign, data)

    (ally,) = [c for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    assert ally.id in mb.battle.non_combatants


def test_shipped_crossroads_fight_starts_beside_the_goblins(data, maps, campaign) -> None:
    state = WorldState(maps, "forest").current
    mb = start_map_battle(
        state, maps["forest"], "goblin_ambush", campaign, data, random.Random(3)
    )

    assert len(enemy_ids(mb)) == 3
    assert mb.battle.combat.surrender_enemy_id == "goblin"
    assert {mb.battle.positions[c] for c in enemy_ids(mb)} == {(10, 7), (10, 9), (10, 5)}


# -- computer control -----------------------------------------------------------


def test_party_turns_are_the_players(data, campaign) -> None:
    _, mb = start(make_map(goblin((9, 5))), campaign, data)

    make_active(mb, "hero")
    assert not is_computer_controlled(mb)
    with pytest.raises(ValueError):
        list(computer_turn(mb, random.Random(1)))
    make_active(mb, enemy_ids(mb)[0])
    assert is_computer_controlled(mb)


def test_enemy_attacks_the_closest_hero_it_can_reach(data, campaign) -> None:
    _, mb = start(make_map(goblin((8, 2))), campaign, data)
    foe = enemy_ids(mb)[0]
    make_active(mb, foe)
    here = mb.battle.positions[foe]
    closest = min(chebyshev(here, mb.battle.positions[m.id]) for m in campaign.active_party)

    steps = list(computer_turn(mb, random.Random(1)))

    assert steps[0].kind == MOVE
    assert steps[0].start == (8, 2) and steps[0].path[-1] == mb.battle.positions[foe]
    attack = next(e for s in steps for e in s.events if e.action_id == "scimitar_slash")
    target = mb.battle.positions[attack.target_id]
    assert chebyshev(here, target) == closest
    assert chebyshev(mb.battle.positions[foe], target) == 1
    assert active(mb.battle).id != foe


def test_enemy_out_of_reach_moves_toward_the_party(data, campaign) -> None:
    _, mb = start(make_map(goblin((28, 2)), size=(30, 8)), campaign, data)
    foe = enemy_ids(mb)[0]
    make_active(mb, foe)

    steps = list(computer_turn(mb, random.Random(1)))

    assert [s.kind for s in steps] == [MOVE]
    assert mb.battle.positions[foe][0] == 22
    assert active(mb.battle).id != foe


def test_enemy_walks_around_a_wall(data, campaign) -> None:
    walls = tuple((6, y) for y in range(0, 6))
    _, mb = start(make_map(goblin((8, 1)), walls=walls), campaign, data)
    foe = enemy_ids(mb)[0]
    make_active(mb, foe)

    list(computer_turn(mb, random.Random(1)))

    assert mb.battle.positions[foe][1] > 1


def test_enemy_ignores_downed_heroes(data, campaign) -> None:
    _, mb = start(make_map(goblin((8, 2))), campaign, data)
    foe = enemy_ids(mb)[0]
    standing = "hero"
    fell(mb, *(m.id for m in campaign.active_party if m.id != standing))
    make_active(mb, foe)

    steps = list(computer_turn(mb, random.Random(1)))

    targets = {e.target_id for s in steps for e in s.events if e.action_id}
    assert targets == {standing}


def test_helper_is_controlled_and_attacks_enemies(data, campaign) -> None:
    campaign.story_flags.add("recruited")
    _, mb = start(make_map(goblin((9, 5)), participants=(helper((7, 5)),)), campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    make_active(mb, ally)

    assert is_computer_controlled(mb)
    steps = list(computer_turn(mb, random.Random(1)))

    assert any(e.action_id == "club_smash" for s in steps for e in s.events)


def test_coward_dashes_off_the_map_through_an_exit(data, campaign) -> None:
    door = ExitDef("door", (0, 6), "other", (0, 0))
    map_data = make_map(goblin((9, 1)), participants=(coward((9, 6)),), exits=(door,))
    state, mb = start(map_data, campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    make_active(mb, ally)

    steps = list(computer_turn(mb, random.Random(1)))

    assert steps[-1].kind == LEAVE
    assert ally in mb.battle.gone and ally not in mb.battle.positions
    assert state.grid.tile((0, 6)).occupant is None
    assert active(mb.battle).id != ally


def test_coward_on_a_far_exit_keeps_fleeing_over_turns(data, campaign) -> None:
    door = ExitDef("door", (0, 0), "other", (0, 0))
    map_data = make_map(
        goblin((20, 1)), participants=(coward((29, 7)),), exits=(door,), size=(30, 8)
    )
    _, mb = start(map_data, campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    make_active(mb, ally)

    list(computer_turn(mb, random.Random(1)))

    assert ally not in mb.battle.gone
    assert mb.battle.positions[ally][0] <= 29 - 12


def test_coward_without_exits_moves_away_from_enemies(data, campaign) -> None:
    map_data = make_map(goblin((8, 2)), participants=(coward((6, 2)),), size=(20, 8))
    _, mb = start(map_data, campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    foe = enemy_ids(mb)[0]
    make_active(mb, ally)
    before = chebyshev(mb.battle.positions[ally], mb.battle.positions[foe])

    list(computer_turn(mb, random.Random(1)))

    assert chebyshev(mb.battle.positions[ally], mb.battle.positions[foe]) > before


# -- aftermath ------------------------------------------------------------------


def test_victory_leaves_only_the_leader_where_the_fight_ended(data, campaign) -> None:
    state, mb = start(make_map(goblin((9, 5)), npcs=(npc("sage", (6, 6)),)), campaign, data)
    mb.battle.grid.move(mb.battle.positions["hero"], (7, 3))
    mb.battle.positions["hero"] = (7, 3)
    fell(mb, *(m.id for m in campaign.active_party))
    win(mb)

    finish_map_battle(mb, campaign)

    assert state.leader_position == (7, 3)
    occupied = {
        (x, y): state.grid.tile((x, y)).occupant
        for x in range(12)
        for y in range(8)
        if state.grid.tile((x, y)).occupant
    }
    assert occupied == {(7, 3): "leader", (6, 6): "npc:sage"}
    assert [m.hp for m in campaign.active_party] == [1, 1, 1, 1]
    assert campaign.victories == 1


def test_npcs_return_after_the_fight_beside_the_leader_if_needed(data, campaign) -> None:
    map_data = make_map(goblin(npc_id="lookout"), npcs=(npc("lookout", (8, 2)),))
    state, mb = start(map_data, campaign, data)
    win(mb)
    mb.battle.grid.move(mb.battle.positions["hero"], (8, 2))
    mb.battle.positions["hero"] = (8, 2)

    finish_map_battle(mb, campaign)

    assert state.leader_position == (8, 2)
    position = state.npc_positions["lookout"]
    assert chebyshev(position, (8, 2)) == 1
    assert state.grid.tile(position).occupant == "npc:lookout"


def test_fled_coward_returns_after_victory(data, campaign) -> None:
    door = ExitDef("door", (0, 6), "other", (0, 0))
    map_data = make_map(
        goblin((9, 1)),
        participants=(coward(npc_id="keeper"),),
        npcs=(npc("keeper", (3, 6)),),
        exits=(door,),
    )
    state, mb = start(map_data, campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    make_active(mb, ally)
    list(computer_turn(mb, random.Random(1)))
    assert ally in mb.battle.gone
    win(mb)

    result = finish_map_battle(mb, campaign)

    assert result.died == ()
    assert state.npc_positions["keeper"] == (3, 6)
    assert state.grid.tile((3, 6)).occupant == "npc:keeper"


def test_downed_civilian_dies_for_good_even_after_victory(data, campaign) -> None:
    map_data = make_map(
        goblin((9, 5)),
        participants=(coward(npc_id="keeper"),),
        npcs=(npc("keeper", (5, 6)),),
    )
    state, mb = start(map_data, campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    fell(mb, ally)
    win(mb)

    result = finish_map_battle(mb, campaign)

    assert result.died == ("keeper",)
    assert "died_keeper" in campaign.story_flags
    assert "keeper" not in state.npc_positions
    assert state.grid.tile((5, 6)).occupant is None


def test_dead_bystander_does_not_fight_again(data, campaign) -> None:
    campaign.story_flags.update({"recruited", "died_merchant"})
    _, mb = start(make_map(goblin((9, 5)), participants=(helper((5, 5)),)), campaign, data)

    assert not any(c.team == "ally" for c in mb.battle.combat.combatants.values())


def test_immortal_civilian_gets_back_up(data, campaign) -> None:
    map_data = make_map(
        goblin((9, 5)),
        participants=(coward(npc_id="keeper"),),
        npcs=(npc("keeper", (5, 6), immortal=True),),
    )
    state, mb = start(map_data, campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    fell(mb, ally)
    win(mb)

    result = finish_map_battle(mb, campaign)

    assert result.died == ()
    assert "died_keeper" not in campaign.story_flags
    assert state.npc_positions["keeper"] == (5, 6)


def test_revived_civilian_survives(data, campaign) -> None:
    _, mb = start(make_map(goblin((9, 5)), participants=(coward((5, 6)),)), campaign, data)
    (ally,) = [c.id for c in mb.battle.combat.combatants.values() if c.team == "ally"]
    mb.battle.combat.combatants[ally].hp = 1
    win(mb)

    assert finish_map_battle(mb, campaign).died == ()


def test_an_ongoing_fight_cannot_be_finished(data, campaign) -> None:
    _, mb = start(make_map(goblin((9, 5))), campaign, data)

    with pytest.raises(ValueError):
        finish_map_battle(mb, campaign)


def test_a_whole_fight_between_computer_and_party_ends(data, campaign) -> None:
    """Enemies left alone with a passive party end the fight in defeat."""
    from fenrigaard.core.turns import end_turn

    _, mb = start(make_map(goblin((9, 2)), goblin((9, 4)), goblin((9, 6))), campaign, data)
    rng = random.Random(5)
    for _ in range(600):
        if mb.battle.combat.outcome is not CombatOutcome.ONGOING:
            break
        if is_computer_controlled(mb):
            list(computer_turn(mb, rng))
        else:
            end_turn(mb.battle)

    assert mb.battle.combat.outcome is CombatOutcome.DEFEAT
    finish_map_battle(mb, campaign)
    assert campaign.defeats == 1


# -- practice map ---------------------------------------------------------------


def test_drill_teleports_to_the_practice_map_and_back(data, maps) -> None:
    world = WorldState(maps, "tavern")
    home, position = world.current, world.current.leader_position

    world.teleport("practice")
    assert world.current_map_id == "practice"
    assert world.current.leader_position == maps["practice"].spawn
    world.return_from_teleport()

    assert world.current_map_id == "tavern"
    assert world.current is home
    assert home.leader_position == position
    assert home.grid.tile(position).occupant == "leader"


def test_every_drill_starts_on_a_clean_practice_map(data, maps, campaign) -> None:
    world = WorldState(maps, "tavern")
    for _ in range(2):
        world.teleport("practice")
        start_map_battle(
            world.current,
            world.current_map,
            "training_drill",
            campaign,
            data,
            random.Random(1),
        )
        world.return_from_teleport()


def test_returning_without_a_teleport_is_an_error(maps) -> None:
    with pytest.raises(ValueError):
        WorldState(maps, "tavern").return_from_teleport()


# -- recruiting in the tavern ---------------------------------------------------


@pytest.mark.parametrize(("die", "recruited"), [(20, True), (1, False)])
def test_merchant_can_be_recruited_after_the_first_choice(
    data, campaign, die: int, recruited: bool
) -> None:
    class Die(random.Random):
        def randint(self, a: int, b: int) -> int:
            return die

    session = EventSession.start(data, "tavern_rumors")
    session.apply(
        resolve_choice(
            session.event, session.node_id, "press_merchant", campaign, rng=Die()
        )
    )
    resolution = resolve_choice(
        session.event, session.node_id, "recruit_merchant", campaign, rng=Die()
    )
    session.apply(resolution)

    assert ("merchant_recruited" in campaign.story_flags) is recruited
    assert session.current_node.is_terminal


def test_recruiting_is_optional(data, campaign) -> None:
    session = EventSession.start(data, "tavern_rumors", "tavern_prepared")
    resolution = resolve_choice(session.event, session.node_id, "set_out", campaign)

    assert session.apply(resolution)
    assert "merchant_recruited" not in campaign.story_flags


def test_a_displaced_creature_never_takes_an_npcs_tile(data, campaign) -> None:
    # The first enemy is pushed off the leader; the tile it would pick holds a later enemy.
    map_data = make_map(
        goblin((2, 2)), goblin(npc_id="lookout"), npcs=(npc("lookout", (2, 1)),)
    )

    _, mb = start(map_data, campaign, data)

    first, second = enemy_ids(mb)
    assert mb.battle.positions[second] == (2, 1)
    assert mb.battle.positions[first] != (2, 1)
