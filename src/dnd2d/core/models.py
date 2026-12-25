"""Pure-Python domain models for races, classes, actions, enemies, encounters, and combat."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from dnd2d.core.dice import RollResult
from dnd2d.core.rules import Ability, AbilityScores


class ActionType(str, Enum):
    """Supported combat action categories."""

    ATTACK = "attack"
    HEAL = "heal"
    DEFEND = "defend"


class TargetSide(str, Enum):
    """Valid targeting side for a combat action."""

    ENEMY = "enemy"
    ALLY = "ally"
    SELF = "self"


class CombatOutcome(str, Enum):
    """Overall state of a combat encounter."""

    ONGOING = "ongoing"
    VICTORY = "victory"
    DEFEAT = "defeat"


@dataclass(frozen=True)
class Race:
    """Playable character race definition loaded from JSON."""

    id: str
    name: str
    ability_bonuses: dict[Ability, int]
    hp_bonus: int = 0
    description: str = ""


@dataclass(frozen=True)
class Action:
    """Combat action or spell definition loaded from JSON."""

    id: str
    name: str
    action_type: ActionType
    target_side: TargetSide
    ability: Ability | None = None
    damage_dice: str | None = None
    heal_dice: str | None = None
    attack_bonus_override: int | None = None
    auto_hit: bool = False
    ac_bonus: int = 0
    description: str = ""


@dataclass(frozen=True)
class CharacterClass:
    """Playable character class definition loaded from JSON."""

    id: str
    name: str
    sprite_id: str
    hit_die: int
    base_ac: int
    base_abilities: AbilityScores
    proficient_abilities: tuple[Ability, ...]
    action_ids: tuple[str, ...]
    description: str = ""


@dataclass(frozen=True)
class EnemyTemplate:
    """Enemy archetype definition loaded from JSON."""

    id: str
    name: str
    sprite_id: str
    max_hp: int
    ac: int
    abilities: AbilityScores
    attack_bonus: int
    action_ids: tuple[str, ...]
    cr: float = 0.25
    description: str = ""


@dataclass(frozen=True)
class EncounterEntry:
    """Weighted enemy spawn entry within an encounter pool."""

    enemy_id: str
    min_count: int
    max_count: int
    weight: int = 1


@dataclass(frozen=True)
class EncounterPool:
    """Encounter table used to generate randomized enemy groups."""

    id: str
    name: str
    min_enemies: int
    max_enemies: int
    entries: tuple[EncounterEntry, ...]
    description: str = ""


@dataclass
class Combatant:
    """Runtime participant in a combat encounter."""

    id: str
    name: str
    team: str
    sprite_id: str
    max_hp: int
    hp: int
    ac: int
    abilities: AbilityScores
    action_ids: tuple[str, ...]
    level: int = 1
    attack_bonus: int | None = None
    temp_ac_bonus: int = 0
    race_id: str | None = None
    class_id: str | None = None
    template_id: str | None = None

    @property
    def is_alive(self) -> bool:
        """Return True while the combatant has remaining hit points."""
        return self.hp > 0

    @property
    def effective_ac(self) -> int:
        """Return base AC plus any temporary defensive bonus."""
        return self.ac + self.temp_ac_bonus


@dataclass(frozen=True)
class CombatEvent:
    """Structured event recorded in the combat log."""

    round_number: int
    event_type: str
    message: str
    actor_id: str | None = None
    target_id: str | None = None
    action_id: str | None = None
    attack_roll: RollResult | None = None
    damage_roll: RollResult | None = None
    heal_roll: RollResult | None = None
    amount: int = 0


@dataclass
class CombatState:
    """Mutable state of an active or finished turn-based encounter."""

    combatants: dict[str, Combatant]
    turn_order: list[str]
    current_turn_index: int = 0
    round_number: int = 1
    outcome: CombatOutcome = CombatOutcome.ONGOING
    log: list[CombatEvent] = field(default_factory=list)


@dataclass(frozen=True)
class CompanionTemplate:
    """Recruitable companion definition loaded from JSON."""

    id: str
    name: str
    race_id: str
    class_id: str
    sprite_id: str
    abilities: AbilityScores
    bio: str = ""
    tavern_greeting: str = ""


@dataclass(frozen=True)
class GameData:
    """Immutable registry of all validated game data loaded from JSON."""

    races: dict[str, Race]
    classes: dict[str, CharacterClass]
    actions: dict[str, Action]
    enemies: dict[str, EnemyTemplate]
    encounters: dict[str, EncounterPool]
    companions: dict[str, CompanionTemplate] = field(default_factory=dict)
