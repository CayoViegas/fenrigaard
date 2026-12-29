"""Unit tests for the D&D 5e dice engine."""

from __future__ import annotations

import random

import pytest

from fenrigaard.core.dice import RollMode, RollResult, parse_dice, roll, roll_damage


class TestParseDice:
    def test_parses_basic_expression(self) -> None:
        assert parse_dice("1d20") == (1, 20, 0)
        assert parse_dice("2d6") == (2, 6, 0)

    def test_parses_positive_and_negative_modifiers(self) -> None:
        assert parse_dice("2d6+3") == (2, 6, 3)
        assert parse_dice("1d8-1") == (1, 8, -1)

    def test_is_whitespace_and_case_tolerant(self) -> None:
        assert parse_dice("  3D8 + 4 ") == (3, 8, 4)
        assert parse_dice("1d20 - 2") == (1, 20, -2)

    @pytest.mark.parametrize(
        "bad_expr",
        [
            "",
            "   ",
            "0d6",
            "2d0",
            "0d0",
            "d20",
            "2d",
            "abc",
            "1d20++2",
            "1d20+2+1",
            "-1d6",
            "1d-6",
        ],
    )
    def test_rejects_invalid_expressions(self, bad_expr: str) -> None:
        with pytest.raises(ValueError):
            parse_dice(bad_expr)


class TestRoll:
    def test_deterministic_with_seeded_rng(self) -> None:
        first = roll("2d6+3", rng=random.Random(42))
        second = roll("2d6+3", rng=random.Random(42))

        assert isinstance(first, RollResult)
        assert first == second
        assert len(first.rolls) == 2
        assert first.kept_rolls == first.rolls
        assert first.modifier == 3
        assert first.total == sum(first.rolls) + 3
        assert first.mode is RollMode.NORMAL
        assert not first.is_critical_hit
        assert not first.is_critical_miss

    def test_advantage_keeps_higher_d20(self) -> None:
        seed = 7
        expected_rng = random.Random(seed)
        r1 = expected_rng.randint(1, 20)
        r2 = expected_rng.randint(1, 20)

        result = roll("1d20+2", rng=random.Random(seed), mode=RollMode.ADVANTAGE)

        assert result.rolls == (r1, r2)
        assert result.kept_rolls == (max(r1, r2),)
        assert result.total == max(r1, r2) + 2
        assert result.mode is RollMode.ADVANTAGE

    def test_disadvantage_keeps_lower_d20(self) -> None:
        seed = 7
        expected_rng = random.Random(seed)
        r1 = expected_rng.randint(1, 20)
        r2 = expected_rng.randint(1, 20)

        result = roll("1d20-1", rng=random.Random(seed), mode=RollMode.DISADVANTAGE)

        assert result.rolls == (r1, r2)
        assert result.kept_rolls == (min(r1, r2),)
        assert result.total == min(r1, r2) - 1
        assert result.mode is RollMode.DISADVANTAGE

    def test_advantage_disadvantage_rejects_non_1d20(self) -> None:
        with pytest.raises(ValueError):
            roll("2d6", rng=random.Random(1), mode=RollMode.ADVANTAGE)
        with pytest.raises(ValueError):
            roll("2d20", rng=random.Random(1), mode=RollMode.DISADVANTAGE)

    def test_detects_natural_20_and_natural_1(self) -> None:
        class FixedRandom(random.Random):
            def __init__(self, values: list[int]) -> None:
                super().__init__(0)
                self._values = iter(values)

            def randint(self, a: int, b: int) -> int:
                return next(self._values)

        crit_hit = roll("1d20+5", rng=FixedRandom([20]))
        assert crit_hit.is_critical_hit is True
        assert crit_hit.is_critical_miss is False
        assert crit_hit.total == 25

        crit_miss = roll("1d20+5", rng=FixedRandom([1]))
        assert crit_miss.is_critical_hit is False
        assert crit_miss.is_critical_miss is True
        assert crit_miss.total == 6

        adv_crit = roll("1d20", rng=FixedRandom([1, 20]), mode=RollMode.ADVANTAGE)
        assert adv_crit.kept_rolls == (20,)
        assert adv_crit.is_critical_hit is True
        assert adv_crit.is_critical_miss is False

        disadv_fumble = roll("1d20", rng=FixedRandom([20, 1]), mode=RollMode.DISADVANTAGE)
        assert disadv_fumble.kept_rolls == (1,)
        assert disadv_fumble.is_critical_hit is False
        assert disadv_fumble.is_critical_miss is True


class TestRollDamage:
    def test_normal_damage_roll(self) -> None:
        result = roll_damage("1d8+3", rng=random.Random(10), critical=False)
        assert len(result.rolls) == 1
        assert result.modifier == 3
        assert result.total == sum(result.rolls) + 3

    def test_critical_doubles_dice_only_not_modifier(self) -> None:
        result = roll_damage("2d6+4", rng=random.Random(10), critical=True)
        assert len(result.rolls) == 4
        assert result.kept_rolls == result.rolls
        assert result.modifier == 4
        assert result.total == sum(result.rolls) + 4

    def test_negative_modifier_clamps_damage_to_zero(self) -> None:
        class MinRandom(random.Random):
            def randint(self, a: int, b: int) -> int:
                return a

        result = roll_damage("1d4-5", rng=MinRandom(0), critical=False)
        assert result.rolls == (1,)
        assert result.modifier == -5
        assert result.total == 0
