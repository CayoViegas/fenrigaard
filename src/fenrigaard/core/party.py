"""Pure-Python campaign state and Tavern party management."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from fenrigaard.core.character_creation import build_companion_combatant
from fenrigaard.core.models import Combatant, CombatOutcome, CombatState, GameData

MAX_PARTY_SIZE = 4


@dataclass
class CampaignState:
    """Persistent campaign state tracking the player, active party, and Tavern roster."""

    player: Combatant
    active_party: list[Combatant]
    tavern_companions: list[Combatant]
    victories: int = 0
    defeats: int = 0
    story_flags: set[str] = field(default_factory=set)

    def can_embark(self) -> bool:
        """Return True only when the active party is full (`MAX_PARTY_SIZE`)."""
        return len(self.active_party) == MAX_PARTY_SIZE

    def recruit_companion(self, companion_id: str) -> Combatant:
        """Move a companion from the Tavern roster into the active party."""
        if len(self.active_party) >= MAX_PARTY_SIZE:
            raise ValueError(
                f"Active party is already full ({MAX_PARTY_SIZE}/{MAX_PARTY_SIZE})."
            )
        if any(member.id == companion_id for member in self.active_party):
            raise ValueError(f"Companion '{companion_id}' is already in the active party.")

        for idx, companion in enumerate(self.tavern_companions):
            if companion.id == companion_id:
                recruited = self.tavern_companions.pop(idx)
                self.active_party.append(recruited)
                return recruited

        raise ValueError(f"Companion '{companion_id}' not found in the Tavern roster.")

    def dismiss_companion(self, companion_id: str) -> Combatant:
        """Remove a recruited companion from the active party back to the Tavern."""
        if companion_id == self.player.id:
            raise ValueError("Cannot dismiss the player hero from the active party.")

        for idx, member in enumerate(self.active_party):
            if member.id == companion_id:
                dismissed = self.active_party.pop(idx)
                self.tavern_companions.append(dismissed)
                return dismissed

        raise ValueError(f"Companion '{companion_id}' is not in the active party.")

    def long_rest(self) -> None:
        """Restore full HP and clear temporary bonuses for all active party members."""
        for member in self.active_party:
            member.hp = member.max_hp
            member.temp_ac_bonus = 0

    def prepare_combat_party(self) -> list[Combatant]:
        """Return combat-ready copies of the active party (requires a full 4/4 party)."""
        if not self.can_embark():
            raise ValueError(
                f"Party must be full ({len(self.active_party)}/{MAX_PARTY_SIZE}) before embarking."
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
    """Initialize a new `CampaignState` with all non-matching class companions in the Tavern."""
    tavern_companions = [
        build_companion_combatant(template, data)
        for template in data.companions.values()
        if template.class_id != player.class_id
    ]
    return CampaignState(
        player=player,
        active_party=[player],
        tavern_companions=tavern_companions,
        victories=0,
        defeats=0,
    )
