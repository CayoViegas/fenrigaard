"""Tests for the turn engine of combat on the map."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.grid import Cover, GridMap, Tile
from fenrigaard.core.models import CombatOutcome, Combatant, GameData
from fenrigaard.core.rules import AbilityScores
from fenrigaard.core.turns import (
    BASE_MOVEMENT,
    Battle,
    Unit,
    action_error,
    active,
    dash,
    disengage,
    end_turn,
    move,
    perform_action,
    provoking_steps,
    reachable,
    remove_creature,
    revive,
    revive_error,
    start_battle,
    target_error,
    valid_targets,
)
from fenrigaard.data_loader.loader import load_game_data

REAL_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class Dice(random.Random):
    """RNG yielding queued `randint` values."""

    def __init__(self, *values: int) -> None:
        super().__init__(0)
        self.values = list(values)

    def randint(self, a: int, b: int) -> int:
        return self.values.pop(0)


@pytest.fixture(scope="module")
def data() -> GameData:
    return load_game_data(REAL_DATA_DIR)


def unit(
    cid: str,
    team: str,
    position: tuple[int, int],
    *actions: str,
    hp: int = 20,
    ac: int = 12,
    fights: bool = True,
    targetable: bool = True,
) -> Unit:
    combatant = Combatant(
        id=cid,
        name=cid.title(),
        team=team,
        sprite_id=cid,
        max_hp=20,
        hp=hp,
        ac=ac,
        abilities=AbilityScores(),
        action_ids=actions or ("longsword_strike",),
        attack_bonus=4,
    )
    return Unit(combatant, position, fights=fights, targetable=targetable)


def floor(width: int = 16, height: int = 7) -> GridMap:
    return GridMap([[Tile() for _ in range(width)] for _ in range(height)])


def battle_of(
    data: GameData, *units: Unit, grid: GridMap | None = None, surrender: str | None = None
) -> Battle:
    """Start a battle in which the turn order is the order of `units`."""
    rolls = {u.combatant.id: 20 - index for index, u in enumerate(units)}
    friends_first = sorted(units, key=lambda u: u.combatant.team == "enemy")
    dice = Dice(*(rolls[u.combatant.id] for u in friends_first))
    return start_battle(grid or floor(), units, data, dice, surrender_enemy_id=surrender)


def hp(battle: Battle, cid: str) -> int:
    return battle.combat.combatants[cid].hp


class TestStart:
    def test_places_units_and_opens_first_turn(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (1, 1)), unit("orc", "enemy", (5, 1)))

        assert battle.grid.tile((1, 1)).occupant == "hero"
        assert active(battle).id == "hero"
        assert battle.turn.movement_left == BASE_MOVEMENT == 6
        assert not battle.turn.action_used and not battle.turn.bonus_used


class TestMovement:
    def test_budget_is_split_around_an_action(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (0, 1)), unit("orc", "enemy", (4, 1)))

        move(battle, (3, 1), Dice())
        perform_action(battle, "longsword_strike", "orc", Dice(1))
        disengage_error = action_error(battle, "longsword_strike")
        move(battle, (3, 4), Dice(1))

        assert disengage_error is not None
        assert battle.turn.movement_left == 0
        assert battle.positions["hero"] == (3, 4)
        assert battle.grid.tile((3, 4)).occupant == "hero"
        assert battle.grid.tile((0, 1)).occupant is None

    def test_passes_allies_and_downed_but_not_standing_enemies(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (0, 0)),
            unit("friend", "ally", (1, 0)),
            unit("fallen", "party", (3, 0), hp=0),
            unit("orc", "enemy", (6, 0)),
            grid=floor(10, 1),
        )

        tiles = reachable(battle)

        assert set(tiles) == {(2, 0), (4, 0), (5, 0)}

    def test_enemy_passes_a_downed_hero_without_provocation(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("orc", "enemy", (0, 0)),
            unit("fallen", "party", (1, 0), hp=0),
            unit("hero", "party", (9, 0)),
            grid=floor(10, 1),
        )

        result = move(battle, (3, 0), Dice())

        assert [e.event_type for e in result.events] == []
        assert result.path == ((1, 0), (2, 0), (3, 0))

    def test_unreachable_destination_is_rejected(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (0, 0)), unit("orc", "enemy", (15, 6)))

        with pytest.raises(ValueError, match="reach"):
            move(battle, (8, 0), Dice())

    def test_dash_adds_base_movement_and_costs_the_action(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (0, 0)), unit("orc", "enemy", (15, 6)))

        dash(battle)

        assert battle.turn.movement_left == 12
        assert (12, 0) in reachable(battle)
        with pytest.raises(ValueError, match="already used"):
            disengage(battle)


class TestOpportunityAttacks:
    def test_leaving_an_adjacent_tile_provokes_one_attack(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (3, 1)), unit("orc", "enemy", (4, 1)))

        result = move(battle, (1, 1), Dice(15, 3))

        assert [e.event_type for e in result.events] == ["opportunity_attack", "attack_hit"]
        assert all(e.position == (3, 1) for e in result.events)
        assert hp(battle, "hero") == 17
        assert battle.positions["hero"] == (1, 1)

    def test_step_that_stays_adjacent_still_provokes(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (3, 1)), unit("orc", "enemy", (4, 1)))

        result = move(battle, (3, 2), Dice(1))

        assert [e.event_type for e in result.events] == ["opportunity_attack", "attack_miss"]

    def test_only_one_per_round(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (3, 1)), unit("orc", "enemy", (4, 1)))

        move(battle, (3, 2), Dice(1))
        assert move(battle, (2, 2), Dice()).events == ()

        end_turn(battle)
        end_turn(battle)
        move(battle, (3, 2), Dice())
        assert move(battle, (2, 2), Dice(1)).events != ()

    def test_disengage_prevents_them(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (3, 1)), unit("orc", "enemy", (4, 1)))

        disengage(battle)

        assert move(battle, (1, 1), Dice()).events == ()

    def test_ranged_and_non_combatant_hostiles_do_not_strike(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (3, 1)),
            unit("archer", "enemy", (4, 1), "longbow_shot"),
            unit("cowed", "enemy", (3, 0), fights=False),
        )

        assert move(battle, (1, 1), Dice()).events == ()

    def test_downed_mover_stops_and_the_turn_passes(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (3, 1), hp=2),
            unit("orc", "enemy", (4, 1)),
            unit("mate", "party", (8, 1)),
        )

        result = move(battle, (1, 1), Dice(15, 8))

        assert battle.positions["hero"] == (3, 1)
        assert result.path == ()
        assert battle.grid.tile((3, 1)).occupant == "hero"
        assert active(battle).id == "orc"

    def test_downed_while_passing_an_ally_falls_on_the_last_free_tile(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (0, 0), hp=1),
            unit("mate", "party", (1, 0)),
            unit("orc", "enemy", (2, 1)),
            grid=floor(8, 2),
        )
        battle.grid.tile((0, 1)).is_walkable = False
        battle.grid.tile((1, 1)).is_walkable = False

        # The orc only reaches the ally's tile, so the blow lands while passing through it.
        move(battle, (3, 0), Dice(15, 4))

        assert battle.positions["hero"] == (0, 0)
        assert battle.grid.tile((0, 0)).occupant == "hero"
        assert battle.grid.tile((1, 0)).occupant == "mate"

    def test_enemy_killed_while_moving_leaves_the_grid(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("orc", "enemy", (4, 1), hp=1),
            unit("hero", "party", (3, 1)),
            unit("other", "enemy", (9, 1)),
        )

        move(battle, (6, 1), Dice(15, 4))

        assert "orc" not in battle.positions
        assert battle.grid.tile((4, 1)).occupant is None
        assert active(battle).id == "hero"


class TestTargeting:
    def test_range_and_melee_reach_give_reasons(self, data: GameData) -> None:
        grid = floor()
        grid.tile((1, 2)).elevation = 2
        battle = battle_of(
            data,
            unit("hero", "party", (0, 1), "longsword_strike", "sacred_flame"),
            unit("far", "enemy", (13, 1)),
            unit("high", "enemy", (1, 2)),
            grid=grid,
        )

        assert "range" in target_error(battle, "sacred_flame", "far")
        assert "reach" in target_error(battle, "longsword_strike", "high")
        assert valid_targets(battle, "longsword_strike") == []

    def test_wall_blocks_sight(self, data: GameData) -> None:
        grid = floor()
        grid.tile((3, 1)).blocks_vision = True
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1), "fire_bolt"),
            unit("orc", "enemy", (6, 1)),
            grid=grid,
        )

        assert "line of sight" in target_error(battle, "fire_bolt", "orc")
        assert target_error(battle, "fire_bolt", "orc", origin=(1, 4)) is None
        with pytest.raises(ValueError, match="line of sight"):
            perform_action(battle, "fire_bolt", "orc", Dice())

    def test_half_cover_adds_two_ac_against_ranged(self, data: GameData) -> None:
        grid = floor()
        grid.tile((5, 1)).cover = Cover.HALF
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1), "fire_bolt"),
            unit("orc", "enemy", (6, 1), ac=12),
            grid=grid,
        )

        (event,) = perform_action(battle, "fire_bolt", "orc", Dice(9))

        assert event.event_type == "attack_miss"  # 9 + 4 = 13 against AC 14
        assert "AC 14" in event.message

    @pytest.mark.parametrize(("mine", "theirs", "total"), [(1, 0, 16), (0, 1, 12)])
    def test_elevation_changes_the_attack_roll(
        self, data: GameData, mine: int, theirs: int, total: int
    ) -> None:
        grid = floor()
        grid.tile((1, 1)).elevation = mine
        grid.tile((2, 1)).elevation = theirs
        battle = battle_of(
            data, unit("hero", "party", (1, 1)), unit("orc", "enemy", (2, 1)), grid=grid
        )

        events = perform_action(battle, "longsword_strike", "orc", Dice(10, 1))

        assert events[0].attack_roll.total == total

    def test_shooting_with_a_hostile_adjacent_takes_minus_one(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1), "fire_bolt", "magic_missile"),
            unit("orc", "enemy", (6, 1)),
            unit("rat", "enemy", (1, 2)),
        )

        (event,) = perform_action(battle, "fire_bolt", "orc", Dice(5))

        assert event.attack_roll.total == 8

    def test_automatic_hits_are_not_penalised(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1), "magic_missile"),
            unit("orc", "enemy", (6, 1)),
            unit("rat", "enemy", (1, 2)),
        )

        perform_action(battle, "magic_missile", "orc", Dice(1, 1))

        assert hp(battle, "orc") == 16

    def test_second_wind_spends_only_the_bonus_action(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1), "longsword_strike", "second_wind", hp=5),
            unit("orc", "enemy", (2, 1)),
        )

        perform_action(battle, "second_wind", "hero", Dice(4))

        assert hp(battle, "hero") == 10
        assert battle.turn.bonus_used and not battle.turn.action_used
        assert action_error(battle, "longsword_strike") is None
        assert active(battle).id == "hero"

    def test_civilians_are_friends_to_the_party_and_prey_to_enemies(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1)),
            unit("civil", "ally", (2, 1), fights=False),
            unit("hidden", "ally", (2, 2), fights=False, targetable=False),
            unit("orc", "enemy", (3, 1)),
        )

        assert valid_targets(battle, "longsword_strike") == []
        end_turn(battle)
        assert action_error(battle, "longsword_strike") is not None
        end_turn(battle)
        end_turn(battle)
        assert [c.id for c in valid_targets(battle, "longsword_strike")] == ["civil"]


class TestDownedAndRevive:
    def test_downed_hero_stays_ignored_and_skipped(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("orc", "enemy", (2, 1)),
            unit("hero", "party", (1, 1), hp=1),
            unit("mate", "party", (3, 1)),
        )

        perform_action(battle, "longsword_strike", "hero", Dice(15, 5))

        assert battle.grid.tile((1, 1)).occupant == "hero"
        assert [c.id for c in valid_targets(battle, "longsword_strike")] == ["mate"]
        end_turn(battle)
        assert active(battle).id == "mate"

    def test_revive_is_a_bonus_action_from_an_adjacent_ally(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1)),
            unit("fallen", "party", (2, 1), hp=0),
            unit("distant", "ally", (8, 1), hp=0),
            unit("orc", "enemy", (10, 1)),
        )

        assert revive_error(battle, "distant") is not None
        revive(battle, "fallen")

        assert hp(battle, "fallen") == 1
        assert battle.turn.bonus_used and not battle.turn.action_used
        assert "already used" in revive_error(battle, "distant")

    def test_healing_raises_a_downed_ally(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("cleric", "party", (1, 1), "cure_wounds"),
            unit("fallen", "party", (2, 1), hp=0),
            unit("orc", "enemy", (10, 1)),
        )

        perform_action(battle, "cure_wounds", "fallen", Dice(6))

        assert hp(battle, "fallen") == 6


class TestEnding:
    def test_defeat_when_heroes_are_down_even_with_allies_standing(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("orc", "enemy", (2, 1)),
            unit("hero", "party", (1, 1), hp=1),
            unit("friend", "ally", (5, 1)),
        )

        perform_action(battle, "longsword_strike", "hero", Dice(15, 5))

        assert battle.combat.outcome is CombatOutcome.DEFEAT
        with pytest.raises(ValueError, match="ended"):
            end_turn(battle)

    def test_victory_when_enemies_fall(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (1, 1)), unit("orc", "enemy", (2, 1), hp=1))

        perform_action(battle, "longsword_strike", "orc", Dice(15, 5))

        assert battle.combat.outcome is CombatOutcome.VICTORY
        assert battle.grid.tile((2, 1)).occupant is None

    def test_last_designated_enemy_surrenders(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1)),
            unit("goblin", "enemy", (2, 1), hp=1),
            surrender="goblin",
        )
        battle.combat.combatants["goblin"].template_id = "goblin"

        perform_action(battle, "longsword_strike", "goblin", Dice(15, 5))

        assert battle.combat.surrendered_enemy_id == "goblin"
        assert hp(battle, "goblin") == 1
        assert battle.grid.tile((2, 1)).occupant == "goblin"

    def test_creature_that_left_takes_no_more_turns(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("coward", "ally", (0, 0), fights=False),
            unit("hero", "party", (1, 1)),
            unit("orc", "enemy", (5, 1)),
        )

        remove_creature(battle, "coward")

        assert battle.gone == {"coward"}
        assert battle.grid.tile((0, 0)).occupant is None
        assert active(battle).id == "hero"
        end_turn(battle)
        end_turn(battle)
        assert active(battle).id == "hero"
        assert battle.combat.round_number == 2


class TestPresentationQueries:
    def test_preview_marks_the_tile_where_a_move_provokes(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (3, 1)), unit("orc", "enemy", (4, 1)))

        assert provoking_steps(battle, (1, 1)) == ((3, 1),)
        assert battle.reacted == set()
        assert hp(battle, "hero") == 20

    def test_preview_counts_each_attacker_once(self, data: GameData) -> None:
        battle = battle_of(
            data,
            unit("hero", "party", (1, 3)),
            unit("orc", "enemy", (1, 2)),
            unit("goblin", "enemy", (5, 2)),
        )

        assert provoking_steps(battle, (7, 3)) == ((1, 3), (4, 3))

    def test_preview_is_empty_without_a_threat(self, data: GameData) -> None:
        battle = battle_of(data, unit("hero", "party", (3, 1)), unit("orc", "enemy", (4, 1)))
        disengage(battle)

        assert provoking_steps(battle, (1, 1)) == ()
        assert provoking_steps(battle, (15, 6)) == ()

    def test_attack_events_carry_the_armor_class_rolled_against(self, data: GameData) -> None:
        grid = floor()
        grid.tile((5, 1)).cover = Cover.HALF
        battle = battle_of(
            data,
            unit("hero", "party", (1, 1), "fire_bolt"),
            unit("orc", "enemy", (6, 1), ac=12),
            grid=grid,
        )

        events = perform_action(battle, "fire_bolt", "orc", Dice(2))

        assert events[0].target_ac == 14


def test_a_defensive_bonus_lasts_until_the_next_turn(data: GameData) -> None:
    wizard = unit("wizard", "party", (1, 1), "arcane_ward", ac=12)
    bandit = unit("bandit", "enemy", (10, 1), "club_smash")
    battle = start_battle(floor(), [wizard, bandit], data, Dice(18, 2))

    perform_action(battle, "arcane_ward", "wizard", Dice())
    assert wizard.combatant.effective_ac == 12 + data.actions["arcane_ward"].ac_bonus

    end_turn(battle)
    end_turn(battle)
    assert wizard.combatant.effective_ac == 12
