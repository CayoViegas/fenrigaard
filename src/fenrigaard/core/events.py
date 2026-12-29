"""Pure-Python branching narrative events engine and multi-stage journey tracker."""

from __future__ import annotations

import random
from dataclasses import dataclass

from fenrigaard.core.dice import RollMode
from fenrigaard.core.models import (
    CombatOutcome,
    CombatState,
    Combatant,
    EventCheck,
    EventChoice,
    EventNode,
    EventOutcome,
    GameData,
    NarrativeEvent,
)
from fenrigaard.core.party import CampaignState
from fenrigaard.core.rules import CheckResult, skill_check


@dataclass(frozen=True)
class ChoiceAvailability:
    """Availability state and unlock tag for a single event choice."""

    choice: EventChoice
    available: bool
    reason: str | None = None
    unlocked_by_tag: str | None = None


@dataclass(frozen=True)
class EventResolution:
    """Structured result of resolving a player's choice on an event node."""

    choice_id: str
    actor_id: str | None
    check_result: CheckResult | None
    outcome: EventOutcome
    applied_summary: tuple[str, ...]
    combat_pool_id: str | None
    next_node_id: str | None


def get_available_choices(node: EventNode, campaign: CampaignState) -> list[ChoiceAvailability]:
    """Evaluate flag, class, and race requirements for every choice on `node`."""
    party_classes = {member.class_id for member in campaign.active_party if member.class_id}
    party_races = {member.race_id for member in campaign.active_party if member.race_id}

    results: list[ChoiceAvailability] = []
    for choice in node.choices:
        blocked_flag = next(
            (flag for flag in choice.forbidden_flags if flag in campaign.story_flags),
            None,
        )
        if blocked_flag is not None:
            results.append(
                ChoiceAvailability(
                    choice=choice,
                    available=False,
                    reason=f"Unavailable due to '{blocked_flag}'.",
                )
            )
            continue

        missing_flags = [
            flag for flag in choice.required_flags if flag not in campaign.story_flags
        ]
        if missing_flags:
            results.append(
                ChoiceAvailability(
                    choice=choice,
                    available=False,
                    reason=f"Requires intel: {', '.join(missing_flags)}.",
                )
            )
            continue

        if choice.required_classes and not any(
            cls_id in party_classes for cls_id in choice.required_classes
        ):
            labels = " / ".join(cls_id.replace("_", " ").title() for cls_id in choice.required_classes)
            results.append(
                ChoiceAvailability(
                    choice=choice,
                    available=False,
                    reason=f"Requires {labels} in party.",
                )
            )
            continue

        if choice.required_races and not any(
            race_id in party_races for race_id in choice.required_races
        ):
            labels = " / ".join(race_id.replace("_", " ").title() for race_id in choice.required_races)
            results.append(
                ChoiceAvailability(
                    choice=choice,
                    available=False,
                    reason=f"Requires {labels} in party.",
                )
            )
            continue

        tag: str | None = None
        if choice.required_classes:
            tag = " / ".join(cls_id.upper() for cls_id in choice.required_classes)
        elif choice.required_races:
            tag = " / ".join(race_id.replace("_", " ").upper() for race_id in choice.required_races)
        elif choice.required_flags:
            tag = f"FLAG: {choice.required_flags[0]}"

        results.append(
            ChoiceAvailability(
                choice=choice,
                available=True,
                reason=None,
                unlocked_by_tag=tag,
            )
        )
    return results


def get_check_mode(check: EventCheck, actor: Combatant, campaign: CampaignState) -> RollMode:
    """Return `RollMode.ADVANTAGE` if the actor or story flags grant advantage on `check`."""
    if actor.class_id is not None and actor.class_id in check.advantage_classes:
        return RollMode.ADVANTAGE
    if actor.race_id is not None and actor.race_id in check.advantage_races:
        return RollMode.ADVANTAGE
    if any(flag in campaign.story_flags for flag in check.advantage_flags):
        return RollMode.ADVANTAGE
    return RollMode.NORMAL


def resolve_choice(
    event: NarrativeEvent,
    node_id: str,
    choice_id: str,
    campaign: CampaignState,
    *,
    actor_id: str | None = None,
    rng: random.Random | None = None,
) -> EventResolution:
    """Resolve `choice_id` on `node_id`, apply effects to `campaign`, and return the outcome."""
    if node_id not in event.nodes:
        raise ValueError(f"Unknown node id '{node_id}' in event '{event.id}'.")
    node = event.nodes[node_id]

    availability_by_id = {
        item.choice.id: item for item in get_available_choices(node, campaign)
    }
    if choice_id not in availability_by_id:
        raise ValueError(f"Unknown choice id '{choice_id}' on node '{node_id}'.")
    availability = availability_by_id[choice_id]
    if not availability.available:
        raise ValueError(
            f"Choice '{choice_id}' is not available: {availability.reason or 'requirements unmet'}."
        )
    choice = availability.choice

    if actor_id is not None:
        actor = next((m for m in campaign.active_party if m.id == actor_id), None)
        if actor is None:
            raise ValueError(f"Actor '{actor_id}' is not in the active party.")
    else:
        actor = campaign.player

    check_result: CheckResult | None = None
    if choice.check is not None:
        mode = get_check_mode(choice.check, actor, campaign)
        check_result = skill_check(
            actor.abilities,
            choice.check.ability,
            choice.check.dc,
            level=actor.level,
            mode=mode,
            rng=rng,
        )
        if check_result.is_critical_success and choice.check.critical_success is not None:
            outcome = choice.check.critical_success
        elif check_result.is_critical_failure and choice.check.critical_failure is not None:
            outcome = choice.check.critical_failure
        elif check_result.success:
            outcome = choice.check.success
        else:
            outcome = choice.check.failure
    else:
        if choice.outcome is None:
            raise ValueError(f"Choice '{choice.id}' has neither check nor direct outcome.")
        outcome = choice.outcome

    effects = outcome.effects
    applied_summary: list[str] = []

    if effects.hp_delta_actor < 0:
        old_hp = actor.hp
        actor.hp = max(1, actor.hp + effects.hp_delta_actor)
        delta = actor.hp - old_hp
        if delta < 0:
            applied_summary.append(f"{actor.name} {delta} HP ({actor.hp}/{actor.max_hp})")
        else:
            applied_summary.append(f"{actor.name} held at 1 HP")
    elif effects.hp_delta_actor > 0:
        old_hp = actor.hp
        actor.hp = min(actor.max_hp, actor.hp + effects.hp_delta_actor)
        delta = actor.hp - old_hp
        applied_summary.append(f"{actor.name} +{delta} HP ({actor.hp}/{actor.max_hp})")

    if effects.hp_delta_party < 0:
        for member in campaign.active_party:
            member.hp = max(1, member.hp + effects.hp_delta_party)
        applied_summary.append(f"Party {effects.hp_delta_party} HP (min 1 HP)")
    elif effects.hp_delta_party > 0:
        for member in campaign.active_party:
            member.hp = min(member.max_hp, member.hp + effects.hp_delta_party)
        applied_summary.append(f"Party +{effects.hp_delta_party} HP")

    for flag in effects.set_flags:
        campaign.story_flags.add(flag)
        applied_summary.append(f"Learned: {flag.replace('_', ' ')}")

    for flag in effects.clear_flags:
        campaign.story_flags.discard(flag)
        applied_summary.append(f"Cleared: {flag.replace('_', ' ')}")

    return EventResolution(
        choice_id=choice.id,
        actor_id=actor.id,
        check_result=check_result,
        outcome=outcome,
        applied_summary=tuple(applied_summary),
        combat_pool_id=outcome.trigger_combat_pool_id,
        next_node_id=outcome.next_node_id,
    )


@dataclass
class JourneyState:
    """Tracks progression across the ordered multi-stage narrative journey."""

    event_ids: tuple[str, ...]
    stage_index: int = 0
    current_node_id: str = ""
    pending_victory_node_id: str | None = None
    pending_surrender_node_id: str | None = None
    is_complete: bool = False

    @classmethod
    def start_journey(cls, data: GameData) -> JourneyState:
        """Create a fresh `JourneyState` starting at the first event in `data.journey_order`."""
        if not data.journey_order:
            raise ValueError("Cannot start journey: no events configured in journey_order.")
        first_event_id = data.journey_order[0]
        if first_event_id not in data.events:
            raise ValueError(f"Journey event '{first_event_id}' not found in game data.")
        first_event = data.events[first_event_id]
        return cls(
            event_ids=data.journey_order,
            stage_index=0,
            current_node_id=first_event.entry_node_id,
            is_complete=False,
        )

    def current_event(self, data: GameData) -> NarrativeEvent:
        """Return the active `NarrativeEvent` for the current journey stage."""
        return data.events[self.event_ids[self.stage_index]]

    def current_node(self, data: GameData) -> EventNode:
        """Return the active `EventNode` inside the current stage's event."""
        return self.current_event(data).nodes[self.current_node_id]

    def register_combat_trigger(self, outcome: EventOutcome) -> None:
        """Store post-combat return nodes before transitioning into `CombatScene`."""
        self.pending_victory_node_id = outcome.on_victory_node_id
        self.pending_surrender_node_id = outcome.on_surrender_node_id

    def advance_to_node_or_next_stage(
        self,
        next_node_id: str | None,
        data: GameData,
    ) -> bool:
        """Move to `next_node_id` or advance to the next stage; returns True when journey ends."""
        if next_node_id is not None:
            event = self.current_event(data)
            if next_node_id not in event.nodes:
                raise ValueError(f"Unknown next_node_id '{next_node_id}' in event '{event.id}'.")
            self.current_node_id = next_node_id
            return False

        self.stage_index += 1
        if self.stage_index >= len(self.event_ids):
            self.is_complete = True
            return True

        next_event = data.events[self.event_ids[self.stage_index]]
        self.current_node_id = next_event.entry_node_id
        return False

    def resolve_combat_return(self, combat_state: CombatState, data: GameData) -> bool:
        """Advance the journey after a victorious combat encounter, honoring surrender branches."""
        if combat_state.outcome is not CombatOutcome.VICTORY:
            self.pending_victory_node_id = None
            self.pending_surrender_node_id = None
            return False

        if (
            combat_state.surrendered_enemy_id is not None
            and self.pending_surrender_node_id is not None
        ):
            target_node_id = self.pending_surrender_node_id
        else:
            target_node_id = self.pending_victory_node_id

        self.pending_victory_node_id = None
        self.pending_surrender_node_id = None
        return self.advance_to_node_or_next_stage(target_node_id, data)
