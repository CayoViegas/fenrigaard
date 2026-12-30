"""Pure-Python D&D 5e character creation rules (Point Buy, 4d6-drop-lowest, builders)."""

from __future__ import annotations

import random
from dataclasses import dataclass

from fenrigaard.core.models import Combatant, CompanionTemplate, GameData
from fenrigaard.core.rules import Ability, AbilityScores

POINT_BUY_BUDGET = 27
POINT_BUY_MIN = 8
POINT_BUY_MAX = 15
POINT_BUY_COSTS: dict[int, int] = {
    8: 0,
    9: 1,
    10: 2,
    11: 3,
    12: 4,
    13: 5,
    14: 7,
    15: 9,
}


@dataclass(frozen=True)
class RolledAbilitySet:
    """Result of rolling six 4d6-drop-lowest ability scores."""

    rolls: tuple[tuple[int, int, int, int], ...]
    totals: tuple[int, ...]


def default_point_buy_scores() -> AbilityScores:
    """Return the starting Point Buy ability scores (all 8s, 27 points remaining)."""
    return AbilityScores(STR=8, DEX=8, CON=8, INT=8, WIS=8, CHA=8)


def point_buy_cost(scores: AbilityScores) -> int:
    """Calculate total SRD Point Buy cost for `scores`.

    Raises:
        ValueError: If any ability score is outside `[POINT_BUY_MIN, POINT_BUY_MAX]`.
    """
    total = 0
    for ability in Ability:
        value = scores.score(ability)
        if value not in POINT_BUY_COSTS:
            raise ValueError(
                f"Point Buy score for {ability.value} must be between "
                f"{POINT_BUY_MIN} and {POINT_BUY_MAX}, got {value}."
            )
        total += POINT_BUY_COSTS[value]
    return total


def point_buy_remaining(scores: AbilityScores) -> int:
    """Return remaining Point Buy points (negative if overspent)."""
    return POINT_BUY_BUDGET - point_buy_cost(scores)


def is_valid_point_buy(scores: AbilityScores) -> bool:
    """Return True if all scores are in `[8, 15]` and total cost is `<= 27`."""
    try:
        return point_buy_cost(scores) <= POINT_BUY_BUDGET
    except ValueError:
        return False


def roll_4d6_drop_lowest(rng: random.Random | None = None) -> RolledAbilitySet:
    """Roll 6 sets of 4d6 dropping the lowest die from each set."""
    generator = rng if rng is not None else random.Random()
    rolls_list: list[tuple[int, int, int, int]] = []
    totals_list: list[int] = []

    for _ in range(6):
        dice = (
            generator.randint(1, 6),
            generator.randint(1, 6),
            generator.randint(1, 6),
            generator.randint(1, 6),
        )
        rolls_list.append(dice)
        totals_list.append(sum(dice) - min(dice))

    return RolledAbilitySet(rolls=tuple(rolls_list), totals=tuple(totals_list))


def build_player_character(
    name: str,
    race_id: str,
    class_id: str,
    base_abilities: AbilityScores,
    data: GameData,
) -> Combatant:
    """Build a validated level-1 player `Combatant` with racial bonuses and HP applied."""
    cleaned_name = name.strip() if isinstance(name, str) else ""
    if not cleaned_name:
        raise ValueError("Character name must be a non-empty string.")
    if race_id not in data.races:
        raise ValueError(f"Unknown race id '{race_id}'.")
    if class_id not in data.classes:
        raise ValueError(f"Unknown class id '{class_id}'.")
    if not data.classes[class_id].playable:
        raise ValueError(f"Class '{class_id}' is not playable.")

    for ability in Ability:
        score = base_abilities.score(ability)
        if score < 3 or score > 20:
            raise ValueError(
                f"Base ability score for {ability.value} must be between 3 and 20, got {score}."
            )

    race = data.races[race_id]
    char_class = data.classes[class_id]
    final_abilities = base_abilities.with_bonuses(race.ability_bonuses)
    max_hp = max(1, char_class.hit_die + final_abilities.modifier(Ability.CON) + race.hp_bonus)

    return Combatant(
        id="player",
        name=cleaned_name,
        team="party",
        sprite_id=char_class.sprite_id,
        max_hp=max_hp,
        hp=max_hp,
        ac=char_class.base_ac,
        abilities=final_abilities,
        action_ids=char_class.action_ids,
        level=1,
        race_id=race.id,
        class_id=char_class.id,
    )


def build_companion_combatant(companion: CompanionTemplate, data: GameData) -> Combatant:
    """Build a level-1 `Combatant` from a `CompanionTemplate` and loaded race/class data."""
    if companion.race_id not in data.races:
        raise ValueError(f"Unknown race id '{companion.race_id}' on companion '{companion.id}'.")
    if companion.class_id not in data.classes:
        raise ValueError(f"Unknown class id '{companion.class_id}' on companion '{companion.id}'.")

    race = data.races[companion.race_id]
    char_class = data.classes[companion.class_id]
    final_abilities = companion.abilities.with_bonuses(race.ability_bonuses)
    max_hp = max(1, char_class.hit_die + final_abilities.modifier(Ability.CON) + race.hp_bonus)

    return Combatant(
        id=companion.id,
        name=companion.name,
        team="party",
        sprite_id=companion.sprite_id,
        max_hp=max_hp,
        hp=max_hp,
        ac=char_class.base_ac,
        abilities=final_abilities,
        action_ids=char_class.action_ids,
        level=1,
        race_id=race.id,
        class_id=char_class.id,
        template_id=companion.id,
    )
