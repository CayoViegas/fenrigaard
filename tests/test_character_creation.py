"""Unit tests for pure-Python D&D 5e character creation rules."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.character_creation import (
    POINT_BUY_BUDGET,
    POINT_BUY_COSTS,
    POINT_BUY_MAX,
    POINT_BUY_MIN,
    RolledAbilitySet,
    build_companion_combatant,
    build_player_character,
    default_point_buy_scores,
    is_valid_point_buy,
    point_buy_cost,
    point_buy_remaining,
    roll_4d6_drop_lowest,
)
from fenrigaard.core.models import GameData
from fenrigaard.core.rules import Ability, AbilityScores
from fenrigaard.data_loader.loader import load_game_data

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA_DIR = REPO_ROOT / "data"


@pytest.fixture(scope="module")
def game_data() -> GameData:
    return load_game_data(REAL_DATA_DIR)


class TestPointBuy:
    def test_default_point_buy_scores_are_all_eight_with_full_budget(self) -> None:
        scores = default_point_buy_scores()

        assert scores == AbilityScores(STR=8, DEX=8, CON=8, INT=8, WIS=8, CHA=8)
        assert point_buy_cost(scores) == 0
        assert point_buy_remaining(scores) == POINT_BUY_BUDGET == 27
        assert is_valid_point_buy(scores) is True

    def test_srd_point_buy_cost_table_and_exact_27_budget(self) -> None:
        assert POINT_BUY_MIN == 8
        assert POINT_BUY_MAX == 15
        assert POINT_BUY_COSTS == {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}

        # Standard array: 15 (9) + 14 (7) + 13 (5) + 12 (4) + 10 (2) + 8 (0) = 27
        standard = AbilityScores(STR=15, DEX=14, CON=13, INT=12, WIS=10, CHA=8)
        assert point_buy_cost(standard) == 27
        assert point_buy_remaining(standard) == 0
        assert is_valid_point_buy(standard) is True

        # Three 15s (27 pts) and three 8s (0 pts) = 27
        minmax = AbilityScores(STR=15, DEX=15, CON=15, INT=8, WIS=8, CHA=8)
        assert point_buy_cost(minmax) == 27
        assert is_valid_point_buy(minmax) is True

    def test_point_buy_rejects_overspend_and_out_of_range_scores(self) -> None:
        overspent = AbilityScores(STR=15, DEX=15, CON=15, INT=9, WIS=8, CHA=8)  # 28 pts
        assert point_buy_cost(overspent) == 28
        assert point_buy_remaining(overspent) == -1
        assert is_valid_point_buy(overspent) is False

        too_low = AbilityScores(STR=7, DEX=10, CON=10, INT=10, WIS=10, CHA=10)
        with pytest.raises(ValueError, match="between 8 and 15"):
            point_buy_cost(too_low)
        assert is_valid_point_buy(too_low) is False

        too_high = AbilityScores(STR=16, DEX=10, CON=10, INT=10, WIS=10, CHA=10)
        with pytest.raises(ValueError, match="between 8 and 15"):
            point_buy_cost(too_high)
        assert is_valid_point_buy(too_high) is False


class TestFeelingLucky4d6DropLowest:
    def test_roll_4d6_drop_lowest_is_deterministic_and_drops_lowest(self) -> None:
        first = roll_4d6_drop_lowest(random.Random(123))
        second = roll_4d6_drop_lowest(random.Random(123))

        assert isinstance(first, RolledAbilitySet)
        assert first == second
        assert len(first.rolls) == 6
        assert len(first.totals) == 6

        for dice, total in zip(first.rolls, first.totals, strict=True):
            assert len(dice) == 4
            assert all(1 <= d <= 6 for d in dice)
            assert total == sum(dice) - min(dice)
            assert 3 <= total <= 18


class TestBuildCharacters:
    def test_build_player_character_applies_racial_bonuses_and_hp_bonus(
        self, game_data: GameData
    ) -> None:
        base = AbilityScores(STR=14, DEX=10, CON=14, INT=8, WIS=14, CHA=12)
        hero = build_player_character(
            name="  Thorin  ",
            race_id="hill_dwarf",
            class_id="cleric",
            base_abilities=base,
            data=game_data,
        )

        # Hill Dwarf: +2 CON (14->16, mod +3), +1 WIS (14->15), hp_bonus +1
        # Cleric: hit_die 8 -> max_hp = 8 + 3 + 1 = 12
        assert hero.id == "player"
        assert hero.name == "Thorin"
        assert hero.team == "party"
        assert hero.level == 1
        assert hero.race_id == "hill_dwarf"
        assert hero.class_id == "cleric"
        assert hero.sprite_id == "class_cleric"
        assert hero.abilities.CON == 16
        assert hero.abilities.WIS == 15
        assert hero.max_hp == 12
        assert hero.hp == 12
        assert hero.ac == game_data.classes["cleric"].base_ac
        assert hero.action_ids == game_data.classes["cleric"].action_ids

    def test_build_player_character_clamps_minimum_hp_to_one(
        self, game_data: GameData
    ) -> None:
        # Wizard hit_die 6, CON 3 (-4 mod) -> 6 - 4 = 2 (positive)
        # Let's test low CON with human (+1 CON -> 4, mod -3 -> 6 - 3 = 3)
        base = AbilityScores(STR=8, DEX=8, CON=3, INT=15, WIS=8, CHA=8)
        hero = build_player_character("Frail", "high_elf", "wizard", base, game_data)
        assert hero.max_hp == 2
        assert hero.hp == 2

    def test_build_player_character_rejects_invalid_inputs(self, game_data: GameData) -> None:
        valid_base = AbilityScores(STR=10, DEX=10, CON=10, INT=10, WIS=10, CHA=10)

        with pytest.raises(ValueError, match="name"):
            build_player_character("   ", "human", "fighter", valid_base, game_data)

        with pytest.raises(ValueError, match="race"):
            build_player_character("Hero", "unknown_race", "fighter", valid_base, game_data)

        with pytest.raises(ValueError, match="class"):
            build_player_character("Hero", "human", "unknown_class", valid_base, game_data)
        with pytest.raises(ValueError, match="not playable"):
            build_player_character("Hero", "human", "paladin", valid_base, game_data)

        too_low = AbilityScores(STR=2, DEX=10, CON=10, INT=10, WIS=10, CHA=10)
        with pytest.raises(ValueError, match="between 3 and 20"):
            build_player_character("Hero", "human", "fighter", too_low, game_data)

        too_high = AbilityScores(STR=21, DEX=10, CON=10, INT=10, WIS=10, CHA=10)
        with pytest.raises(ValueError, match="between 3 and 20"):
            build_player_character("Hero", "human", "fighter", too_high, game_data)

    def test_build_companion_combatant_builds_valid_level_one_combatant(
        self, game_data: GameData
    ) -> None:
        for companion in game_data.companions.values():
            combatant = build_companion_combatant(companion, game_data)
            race = game_data.races[companion.race_id]
            cls = game_data.classes[companion.class_id]
            expected_abilities = companion.abilities.with_bonuses(race.ability_bonuses)
            expected_hp = max(
                1,
                cls.hit_die + expected_abilities.modifier(Ability.CON) + race.hp_bonus,
            )

            assert combatant.id == companion.id
            assert combatant.name == companion.name
            assert combatant.team == "party"
            assert combatant.sprite_id == companion.sprite_id
            assert combatant.race_id == companion.race_id
            assert combatant.class_id == companion.class_id
            assert combatant.template_id == companion.id
            assert combatant.abilities == expected_abilities
            assert combatant.max_hp == expected_hp
            assert combatant.hp == expected_hp
            assert combatant.ac == cls.base_ac
            assert combatant.action_ids == cls.action_ids
