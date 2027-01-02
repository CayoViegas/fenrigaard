"""Pure-Python domain models for races, classes, actions, enemies, encounters, and combat."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from fenrigaard.core.dice import RollResult
from fenrigaard.core.rules import Ability, AbilityScores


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


class ActionCost(str, Enum):
    """Which part of a turn an action spends."""

    ACTION = "action"
    BONUS = "bonus"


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
    range: int = 1
    """Reach in tiles; 0 for actions that only target their user."""
    cost: ActionCost = ActionCost.ACTION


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
    playable: bool = False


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
class EncounterInfo:
    """Name and surrender rule of a fight; who takes part is declared by the maps."""

    id: str
    name: str
    description: str = ""
    surrender_enemy_id: str | None = None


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
    position: tuple[int, int] | None = None
    """For combat on the map: the tile being left when a move provokes this event."""
    target_ac: int | None = None
    """The armor class an attack roll was made against, modifiers included."""


@dataclass
class CombatState:
    """Mutable state of an active or finished turn-based encounter."""

    combatants: dict[str, Combatant]
    turn_order: list[str]
    current_turn_index: int = 0
    round_number: int = 1
    outcome: CombatOutcome = CombatOutcome.ONGOING
    log: list[CombatEvent] = field(default_factory=list)
    surrender_enemy_id: str | None = None
    surrendered_enemy_id: str | None = None


@dataclass(frozen=True)
class EventEffect:
    """Immediate state mutations applied when an event outcome resolves."""

    hp_delta_actor: int = 0
    hp_delta_party: int = 0
    set_flags: tuple[str, ...] = ()
    clear_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class EventOutcome:
    """Result branch of a narrative choice or ability check."""

    next_node_id: str | None
    outcome_text: str
    effects: EventEffect = field(default_factory=EventEffect)
    trigger_combat_pool_id: str | None = None
    on_victory_node_id: str | None = None
    on_surrender_node_id: str | None = None


@dataclass(frozen=True)
class EventCheck:
    """Ability check configuration for a branching event choice."""

    ability: Ability
    dc: int
    success: EventOutcome
    failure: EventOutcome
    critical_success: EventOutcome | None = None
    critical_failure: EventOutcome | None = None
    advantage_classes: tuple[str, ...] = ()
    advantage_races: tuple[str, ...] = ()
    advantage_flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class EventChoice:
    """Selectable option inside a narrative event node."""

    id: str
    label: str
    description: str = ""
    required_flags: tuple[str, ...] = ()
    forbidden_flags: tuple[str, ...] = ()
    required_classes: tuple[str, ...] = ()
    required_races: tuple[str, ...] = ()
    check: EventCheck | None = None
    outcome: EventOutcome | None = None


@dataclass(frozen=True)
class EventNode:
    """Single narrative beat inside a branching event graph."""

    id: str
    title: str
    art_id: str
    text: str
    choices: tuple[EventChoice, ...] = ()
    speaker: str | None = None
    is_terminal: bool = False
    backdrop: bool = False


@dataclass(frozen=True)
class NarrativeEvent:
    """Complete branching narrative event loaded from JSON."""

    id: str
    title: str
    entry_node_id: str
    nodes: dict[str, EventNode]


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
    encounters: dict[str, EncounterInfo]
    companions: dict[str, CompanionTemplate] = field(default_factory=dict)
    events: dict[str, NarrativeEvent] = field(default_factory=dict)
    journey_order: tuple[str, ...] = ()
    allies: dict[str, EnemyTemplate] = field(default_factory=dict)
    """Stat blocks of non-party creatures that can take part in a fight."""
