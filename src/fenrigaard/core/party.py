"""Pure-Python campaign state and party management."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from fenrigaard.core.character_creation import build_companion_combatant
from fenrigaard.core.models import (
    Combatant,
    CombatOutcome,
    CombatState,
    CompanionTemplate,
    GameData,
)

MAX_PARTY_SIZE = 4


@dataclass
class CampaignState:
    """Persistent campaign state tracking the player and the fixed party."""

    player: Combatant
    active_party: list[Combatant]
    playable_classes: frozenset[str]
    victories: int = 0
    defeats: int = 0
    story_flags: set[str] = field(default_factory=set)

    def can_embark(self) -> bool:
        """Return True only when the party is full (`MAX_PARTY_SIZE`)."""
        return len(self.active_party) == MAX_PARTY_SIZE

    def long_rest(self) -> None:
        """Restore full HP and clear temporary bonuses for all active party members."""
        for member in self.active_party:
            member.hp = member.max_hp
            member.temp_ac_bonus = 0

    def prepare_combat_party(self) -> list[Combatant]:
        """Return combat-ready copies of the active party (requires a full 4/4 party)."""
        if not self.can_embark():
            raise ValueError(
                f"Party must be full ({len(self.active_party)}/{MAX_PARTY_SIZE}) before a fight."
            )
        return [replace(member, temp_ac_bonus=0) for member in self.active_party]

    def apply_combat_results(self, combat_state: CombatState) -> None:
        """Record encounter outcome and sync post-combat HP back to the active party."""
        if combat_state.outcome is CombatOutcome.VICTORY:
            self.victories += 1
        elif combat_state.outcome is CombatOutcome.DEFEAT:
            self.defeats += 1

        for member in self.active_party:
            combatant = combat_state.combatants.get(member.id)
            if combatant is not None:
                member.hp = max(1, min(member.max_hp, combatant.hp))
            member.temp_ac_bonus = 0


def create_campaign(player: Combatant, data: GameData) -> CampaignState:
    """Initialize a campaign: the leader plus one companion per other playable class."""
    playable = frozenset(cls.id for cls in data.classes.values() if cls.playable)
    # One companion per playable class, in the order companions are listed in data.
    companions: dict[str, CompanionTemplate] = {}
    for template in data.companions.values():
        if template.class_id in playable:
            companions.setdefault(template.class_id, template)
    missing = playable - companions.keys()
    if missing:
        raise ValueError(f"No companion is defined for playable class '{min(missing)}'.")

    party = [player] + [
        build_companion_combatant(template, data)
        for class_id, template in companions.items()
        if class_id != player.class_id
    ]
    return CampaignState(
        player=player,
        active_party=party,
        playable_classes=playable,
    )
