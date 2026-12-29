"""D&D 5e ability scores, modifiers, proficiency bonus, and generic skill checks."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from fenrigaard.core.dice import RollMode, RollResult, roll


class Ability(str, Enum):
    """The six core D&D 5e abilities."""

    STR = "STR"
    DEX = "DEX"
    CON = "CON"
    INT = "INT"
    WIS = "WIS"
    CHA = "CHA"


@dataclass(frozen=True)
class AbilityScores:
    """Container for the six D&D 5e ability scores."""

    STR: int = 10
    DEX: int = 10
    CON: int = 10
    INT: int = 10
    WIS: int = 10
    CHA: int = 10

    def score(self, ability: Ability) -> int:
        """Return the raw score for the given ability."""
        return int(getattr(self, ability.value))

    def modifier(self, ability: Ability) -> int:
        """Return the D&D 5e modifier `floor((score - 10) / 2)` for the given ability."""
        return math.floor((self.score(ability) - 10) / 2)

    def with_bonuses(self, bonuses: Mapping[Ability, int]) -> AbilityScores:
        """Return a new `AbilityScores` instance with racial or other bonuses applied."""
        return AbilityScores(
            STR=self.STR + bonuses.get(Ability.STR, 0),
            DEX=self.DEX + bonuses.get(Ability.DEX, 0),
            CON=self.CON + bonuses.get(Ability.CON, 0),
            INT=self.INT + bonuses.get(Ability.INT, 0),
            WIS=self.WIS + bonuses.get(Ability.WIS, 0),
            CHA=self.CHA + bonuses.get(Ability.CHA, 0),
        )


def proficiency_bonus(level: int) -> int:
    """Return the D&D 5e proficiency bonus for a character level (`>= 1`)."""
    if level < 1:
        raise ValueError(f"Character level must be at least 1, got {level}.")
    return 2 + (level - 1) // 4


@dataclass(frozen=True)
class CheckResult:
    """Structured outcome of an ability or skill check."""

    ability: Ability
    dc: int
    roll_result: RollResult
    modifier: int
    proficiency: int
    total: int
    success: bool
    is_critical_success: bool
    is_critical_failure: bool


def skill_check(
    scores: AbilityScores,
    ability: Ability,
    dc: int,
    *,
    proficient: bool = False,
    level: int = 1,
    bonus: int = 0,
    mode: RollMode = RollMode.NORMAL,
    rng: random.Random | None = None,
) -> CheckResult:
    """Perform a generic D&D 5e ability/skill check (`1d20 + mod + prof + bonus >= DC`)."""
    if level < 1:
        raise ValueError(f"Character level must be at least 1, got {level}.")

    mod = scores.modifier(ability)
    prof = proficiency_bonus(level) if proficient else 0
    roll_result = roll("1d20", rng=rng, mode=mode)
    total = roll_result.total + mod + prof + bonus

    return CheckResult(
        ability=ability,
        dc=dc,
        roll_result=roll_result,
        modifier=mod,
        proficiency=prof,
        total=total,
        success=total >= dc,
        is_critical_success=roll_result.is_critical_hit,
        is_critical_failure=roll_result.is_critical_miss,
    )
