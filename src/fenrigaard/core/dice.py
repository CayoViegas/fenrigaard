"""D&D 5e dice expression parser and deterministic roller."""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from enum import Enum

_DICE_PATTERN = re.compile(r"^\s*(\d+)\s*[dD]\s*(\d+)\s*(?:([+-])\s*(\d+)\s*)?$")


class RollMode(str, Enum):
    """D20 roll mode supporting normal, advantage, and disadvantage."""

    NORMAL = "normal"
    ADVANTAGE = "advantage"
    DISADVANTAGE = "disadvantage"


@dataclass(frozen=True)
class RollResult:
    """Structured outcome of a dice roll."""

    expression: str
    rolls: tuple[int, ...]
    kept_rolls: tuple[int, ...]
    modifier: int
    total: int
    mode: RollMode
    is_critical_hit: bool
    is_critical_miss: bool


def parse_dice(expression: str) -> tuple[int, int, int]:
    """Parse a dice expression (`NdS`, `NdS+M`, or `NdS-M`) into `(count, sides, modifier)`.

    Raises:
        ValueError: If the expression is malformed or has fewer than 1 die or 1 side.
    """
    if not isinstance(expression, str):
        raise ValueError(f"Dice expression must be a string, got {type(expression).__name__}.")

    match = _DICE_PATTERN.match(expression)
    if match is None:
        raise ValueError(f"Invalid dice expression: {expression!r}")

    count = int(match.group(1))
    sides = int(match.group(2))
    sign = match.group(3)
    mod_digits = match.group(4)

    if count < 1:
        raise ValueError(f"Dice count must be at least 1, got {count} in {expression!r}.")
    if sides < 1:
        raise ValueError(f"Dice sides must be at least 1, got {sides} in {expression!r}.")

    modifier = 0
    if sign is not None and mod_digits is not None:
        modifier = int(mod_digits) if sign == "+" else -int(mod_digits)

    return count, sides, modifier


def roll(
    expression: str,
    rng: random.Random | None = None,
    mode: RollMode = RollMode.NORMAL,
) -> RollResult:
    """Roll a dice expression deterministically when `rng` is supplied.

    Advantage and disadvantage are supported for `1d20` expressions (with optional modifier).
    """
    count, sides, modifier = parse_dice(expression)
    generator = rng if rng is not None else random.Random()

    if mode in (RollMode.ADVANTAGE, RollMode.DISADVANTAGE):
        if count != 1 or sides != 20:
            raise ValueError(
                f"RollMode.{mode.name} is only supported for 1d20 expressions, got {expression!r}."
            )
        first = generator.randint(1, 20)
        second = generator.randint(1, 20)
        rolls = (first, second)
        kept = (max(first, second),) if mode is RollMode.ADVANTAGE else (min(first, second),)
    else:
        rolls = tuple(generator.randint(1, sides) for _ in range(count))
        kept = rolls

    total = sum(kept) + modifier
    is_d20_single = sides == 20 and len(kept) == 1
    is_critical_hit = is_d20_single and kept[0] == 20
    is_critical_miss = is_d20_single and kept[0] == 1

    return RollResult(
        expression=expression.strip(),
        rolls=rolls,
        kept_rolls=kept,
        modifier=modifier,
        total=total,
        mode=mode,
        is_critical_hit=is_critical_hit,
        is_critical_miss=is_critical_miss,
    )


def roll_damage(
    expression: str,
    rng: random.Random | None = None,
    critical: bool = False,
) -> RollResult:
    """Roll damage dice, doubling dice count on a critical hit and clamping total to >= 0."""
    count, sides, modifier = parse_dice(expression)
    generator = rng if rng is not None else random.Random()

    dice_count = count * 2 if critical else count
    rolls = tuple(generator.randint(1, sides) for _ in range(dice_count))
    total = max(0, sum(rolls) + modifier)

    return RollResult(
        expression=expression.strip(),
        rolls=rolls,
        kept_rolls=rolls,
        modifier=modifier,
        total=total,
        mode=RollMode.NORMAL,
        is_critical_hit=False,
        is_critical_miss=False,
    )
