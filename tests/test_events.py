"""Unit tests for the pure-Python branching events engine and journey state."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.character_creation import build_player_character
from fenrigaard.core.combat import start_combat
from fenrigaard.core.dice import RollMode
from fenrigaard.core.events import (
    ChoiceAvailability,
    EventResolution,
    JourneyState,
    get_available_choices,
    get_check_mode,
    resolve_choice,
)
from fenrigaard.core.models import (
    CombatOutcome,
    Combatant,
    EventCheck,
    EventChoice,
    EventEffect,
    EventNode,
    EventOutcome,
    GameData,
    NarrativeEvent,
)
from fenrigaard.core.party import CampaignState, create_campaign
from fenrigaard.core.rules import Ability, AbilityScores
from fenrigaard.data_loader.loader import load_game_data

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA_DIR = REPO_ROOT / "data"


class FixedRandom(random.Random):
    """Deterministic RNG yielding a fixed sequence of randint values."""

    def __init__(self, values: list[int]) -> None:
        super().__init__(0)
        self._values = iter(values)

    def randint(self, a: int, b: int) -> int:
        return next(self._values)


@pytest.fixture(scope="module")
def game_data() -> GameData:
    return load_game_data(REAL_DATA_DIR)


def _make_campaign(
    game_data: GameData,
    *,
    class_id: str = "fighter",
    race_id: str = "human",
    recruit_classes: tuple[str, ...] = ("wizard", "rogue", "cleric"),
) -> CampaignState:
    player = build_player_character(
        name="Tav",
        race_id=race_id,
        class_id=class_id,
        base_abilities=AbilityScores(STR=15, DEX=14, CON=13, INT=12, WIS=10, CHA=14),
        data=game_data,
    )
    campaign = create_campaign(player, game_data)
    for target_cls in recruit_classes:
        comp = next(c for c in campaign.tavern_companions if c.class_id == target_cls)
        campaign.recruit_companion(comp.id)
    return campaign


def _sample_event() -> NarrativeEvent:
    node_start = EventNode(
        id="start",
        title="Crossroads",
        art_id="forest_road",
        text="A shadowy figure blocks the road.",
        choices=(
            EventChoice(
                id="flag_only",
                label="Use password",
                required_flags=("knows_password",),
                outcome=EventOutcome(
                    next_node_id="end_peaceful",
                    outcome_text="They step aside.",
                    effects=EventEffect(set_flags=("passed_peacefully",)),
                ),
            ),
            EventChoice(
                id="not_if_hostile",
                label="Greet warmly",
                forbidden_flags=("hostile_reputation",),
                outcome=EventOutcome(
                    next_node_id="end_peaceful",
                    outcome_text="They nod politely.",
                ),
            ),
            EventChoice(
                id="class_only",
                label="Track the hidden trail",
                required_classes=("ranger", "druid"),
                outcome=EventOutcome(
                    next_node_id="end_peaceful",
                    outcome_text="You slip around the ambush.",
                ),
            ),
            EventChoice(
                id="race_only",
                label="Speak Elvish",
                required_races=("high_elf", "wood_elf"),
                outcome=EventOutcome(
                    next_node_id="end_peaceful",
                    outcome_text="The scouts lower their bows.",
                ),
            ),
            EventChoice(
                id="check_trap",
                label="Disarm the rune",
                check=EventCheck(
                    ability=Ability.INT,
                    dc=13,
                    advantage_classes=("wizard",),
                    advantage_races=("high_elf",),
                    advantage_flags=("knows_shrine_secret",),
                    success=EventOutcome(
                        next_node_id="end_peaceful",
                        outcome_text="You disarm the rune safely.",
                        effects=EventEffect(
                            hp_delta_party=3,
                            set_flags=("rune_disarmed",),
                            clear_flags=("cursed",),
                        ),
                    ),
                    failure=EventOutcome(
                        next_node_id="end_peaceful",
                        outcome_text="Arcane sparks sear your hands!",
                        effects=EventEffect(hp_delta_actor=-10, hp_delta_party=-5),
                    ),
                    critical_success=EventOutcome(
                        next_node_id="end_peaceful",
                        outcome_text="A brilliant flash restores your vigor!",
                        effects=EventEffect(hp_delta_party=6, set_flags=("rune_mastery",)),
                    ),
                    critical_failure=EventOutcome(
                        next_node_id="end_peaceful",
                        outcome_text="The rune detonates violently!",
                        effects=EventEffect(hp_delta_actor=-20),
                    ),
                ),
            ),
        ),
    )
    node_end = EventNode(
        id="end_peaceful",
        title="Road Cleared",
        art_id="forest_road",
        text="You continue onward.",
        is_terminal=True,
    )
    return NarrativeEvent(
        id="test_event",
        title="Test Event",
        entry_node_id="start",
        nodes={"start": node_start, "end_peaceful": node_end},
    )


class TestChoiceAvailability:
    def test_evaluates_flags_classes_and_races(self, game_data: GameData) -> None:
        campaign = _make_campaign(
            game_data,
            class_id="fighter",
            race_id="human",
            recruit_classes=("rogue", "cleric", "barbarian"),
        )
        event = _sample_event()
        node = event.nodes["start"]

        avail_map = {a.choice.id: a for a in get_available_choices(node, campaign)}
        assert isinstance(avail_map["flag_only"], ChoiceAvailability)
        assert avail_map["flag_only"].available is False
        assert avail_map["flag_only"].reason is not None

        assert avail_map["not_if_hostile"].available is True
        assert avail_map["class_only"].available is False
        assert avail_map["race_only"].available is False
        assert avail_map["check_trap"].available is True

        # Setting required flag unlocks flag_only; setting forbidden flag locks not_if_hostile
        campaign.story_flags.add("knows_password")
        campaign.story_flags.add("hostile_reputation")
        avail_map2 = {a.choice.id: a for a in get_available_choices(node, campaign)}
        assert avail_map2["flag_only"].available is True
        assert avail_map2["flag_only"].unlocked_by_tag is not None
        assert avail_map2["not_if_hostile"].available is False

    def test_party_class_and_race_unlock_special_choices(self, game_data: GameData) -> None:
        campaign = _make_campaign(
            game_data,
            class_id="ranger",
            race_id="high_elf",
            recruit_classes=("fighter", "rogue", "cleric"),
        )
        event = _sample_event()
        avail_map = {a.choice.id: a for a in get_available_choices(event.nodes["start"], campaign)}
        assert avail_map["class_only"].available is True
        assert avail_map["class_only"].unlocked_by_tag is not None
        assert avail_map["race_only"].available is True
        assert avail_map["race_only"].unlocked_by_tag is not None


class TestCheckModeAndResolution:
    def test_get_check_mode_grants_advantage_for_class_race_or_flag(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(
            game_data,
            class_id="fighter",
            race_id="human",
            recruit_classes=("wizard", "rogue", "cleric"),
        )
        check = _sample_event().nodes["start"].choices[-1].check
        assert check is not None

        fighter = campaign.player
        wizard = next(m for m in campaign.active_party if m.class_id == "wizard")

        assert get_check_mode(check, fighter, campaign) is RollMode.NORMAL
        assert get_check_mode(check, wizard, campaign) is RollMode.ADVANTAGE

        # Story flag grants Advantage even to the human fighter
        campaign.story_flags.add("knows_shrine_secret")
        assert get_check_mode(check, fighter, campaign) is RollMode.ADVANTAGE

    def test_resolve_choice_success_applies_heal_and_flags(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        campaign.story_flags.add("cursed")
        for member in campaign.active_party:
            member.hp = max(1, member.max_hp - 4)

        event = _sample_event()
        # Fighter has INT 13 (+1 mod). Roll 12 -> total 13 >= DC 13 (success)
        res = resolve_choice(
            event,
            "start",
            "check_trap",
            campaign,
            actor_id=campaign.player.id,
            rng=FixedRandom([12]),
        )
        assert isinstance(res, EventResolution)
        assert res.check_result is not None
        assert res.check_result.success is True
        assert res.next_node_id == "end_peaceful"
        assert "rune_disarmed" in campaign.story_flags
        assert "cursed" not in campaign.story_flags
        assert all(m.hp <= m.max_hp for m in campaign.active_party)

    def test_resolve_choice_trap_damage_strictly_clamps_at_one_hp(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(game_data)
        for member in campaign.active_party:
            member.hp = 2

        event = _sample_event()
        # Roll 2 (+1 INT = 3 < DC 13) -> failure deals -10 actor and -5 party
        res = resolve_choice(
            event,
            "start",
            "check_trap",
            campaign,
            actor_id=campaign.player.id,
            rng=FixedRandom([2]),
        )
        assert res.check_result is not None
        assert res.check_result.success is False
        assert all(m.hp == 1 for m in campaign.active_party)

    def test_resolve_choice_uses_critical_success_and_critical_failure_branches(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(game_data)
        event = _sample_event()

        crit_res = resolve_choice(
            event,
            "start",
            "check_trap",
            campaign,
            actor_id=campaign.player.id,
            rng=FixedRandom([20]),
        )
        assert crit_res.check_result is not None
        assert crit_res.check_result.is_critical_success is True
        assert "rune_mastery" in campaign.story_flags

        fumble_res = resolve_choice(
            event,
            "start",
            "check_trap",
            campaign,
            actor_id=campaign.player.id,
            rng=FixedRandom([1]),
        )
        assert fumble_res.check_result is not None
        assert fumble_res.check_result.is_critical_failure is True
        assert campaign.player.hp == 1  # -20 HP clamped at 1 HP

    def test_resolve_choice_rejects_unavailable_choice(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        event = _sample_event()

        with pytest.raises(ValueError, match="not available"):
            resolve_choice(event, "start", "flag_only", campaign, rng=FixedRandom([]))


class TestJourneyStateAndRealFourStageJourney:
    def test_journey_progresses_across_all_four_real_stages(self, game_data: GameData) -> None:
        journey = JourneyState.start_journey(game_data)

        assert journey.event_ids == (
            "tavern_rumors",
            "forest_crossroads",
            "wayside_shrine",
            "cavern_gate",
        )
        assert journey.stage_index == 0
        assert journey.current_event(game_data).id == "tavern_rumors"
        assert journey.current_node(game_data).art_id == "tavern_hearth"
        assert journey.is_complete is False

        # Advance through all 4 stages
        assert journey.advance_to_node_or_next_stage(None, game_data) is False
        assert journey.current_event(game_data).id == "forest_crossroads"
        assert journey.current_node(game_data).art_id == "forest_road"

        assert journey.advance_to_node_or_next_stage(None, game_data) is False
        assert journey.current_event(game_data).id == "wayside_shrine"
        assert journey.current_node(game_data).art_id == "forest_shrine"

        assert journey.advance_to_node_or_next_stage(None, game_data) is False
        assert journey.current_event(game_data).id == "cavern_gate"
        assert journey.current_node(game_data).art_id == "cavern_gate"

        assert journey.advance_to_node_or_next_stage(None, game_data) is True
        assert journey.is_complete is True

    def test_resolve_combat_return_routes_surrender_vs_normal_victory(
        self, game_data: GameData
    ) -> None:
        journey = JourneyState.start_journey(game_data)
        # Move to forest_crossroads
        journey.advance_to_node_or_next_stage(None, game_data)
        event = journey.current_event(game_data)
        assert event.id == "forest_crossroads"

        # Find a choice/outcome that has both on_victory_node_id and on_surrender_node_id
        combat_outcome: EventOutcome | None = None
        for node in event.nodes.values():
            for choice in node.choices:
                candidates = (
                    [choice.outcome]
                    if choice.outcome is not None
                    else [
                        choice.check.success,
                        choice.check.failure,
                        choice.check.critical_success,
                        choice.check.critical_failure,
                    ]
                    if choice.check is not None
                    else []
                )
                for out in candidates:
                    if (
                        out is not None
                        and out.trigger_combat_pool_id == "goblin_ambush"
                        and out.on_surrender_node_id is not None
                        and out.on_victory_node_id is not None
                    ):
                        combat_outcome = out
                        break
        assert combat_outcome is not None

        party = [
            Combatant(
                id="hero",
                name="Hero",
                team="party",
                sprite_id="class_fighter",
                max_hp=12,
                hp=12,
                ac=16,
                abilities=AbilityScores(STR=14, DEX=12, CON=14),
                action_ids=("longsword_strike",),
            )
        ]
        goblin = Combatant(
            id="enemy_1",
            name="Goblin",
            team="enemy",
            sprite_id="enemy_goblin",
            max_hp=7,
            hp=1,
            ac=14,
            abilities=AbilityScores(DEX=14),
            action_ids=("scimitar_slash",),
            template_id="goblin",
        )

        # Case 1: Surrender victory routes to on_surrender_node_id
        journey.register_combat_trigger(combat_outcome)
        state_surrender = start_combat(
            party, [goblin], game_data, FixedRandom([15, 5]), surrender_enemy_id="goblin"
        )
        state_surrender.outcome = CombatOutcome.VICTORY
        state_surrender.surrendered_enemy_id = "enemy_1"

        completed = journey.resolve_combat_return(state_surrender, game_data)
        assert completed is False
        assert journey.current_node_id == combat_outcome.on_surrender_node_id

        # Case 2: Standard victory routes to on_victory_node_id
        journey.register_combat_trigger(combat_outcome)
        state_normal = start_combat(party, [goblin], game_data, FixedRandom([15, 5]))
        state_normal.outcome = CombatOutcome.VICTORY
        state_normal.surrendered_enemy_id = None

        completed2 = journey.resolve_combat_return(state_normal, game_data)
        assert completed2 is False
        assert journey.current_node_id == combat_outcome.on_victory_node_id
