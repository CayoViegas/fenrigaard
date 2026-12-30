"""Unit tests for the pure-Python branching events engine."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.character_creation import build_player_character
from fenrigaard.core.dice import RollMode
from fenrigaard.core.events import (
    ChoiceAvailability,
    EventResolution,
    EventSession,
    get_available_choices,
    get_check_mode,
    playable_only,
    resolve_choice,
)
from fenrigaard.core.models import (
    CombatOutcome,
    CombatState,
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
) -> CampaignState:
    player = build_player_character(
        name="Tav",
        race_id=race_id,
        class_id=class_id,
        base_abilities=AbilityScores(STR=15, DEX=14, CON=13, INT=12, WIS=10, CHA=14),
        data=game_data,
    )
    return create_campaign(player, game_data)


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
        # A wizard leader leaves out Lyra, the only elf companion.
        campaign = _make_campaign(game_data, class_id="wizard")
        event = _sample_event()
        node = event.nodes["start"]

        avail_map = {a.choice.id: a for a in get_available_choices(node, campaign)}
        assert isinstance(avail_map["flag_only"], ChoiceAvailability)
        assert avail_map["flag_only"].available is False
        assert avail_map["flag_only"].reason is not None

        assert avail_map["not_if_hostile"].available is True
        assert "class_only" not in avail_map
        assert avail_map["race_only"].available is False
        assert avail_map["check_trap"].available is True

        # Setting required flag unlocks flag_only; setting forbidden flag locks not_if_hostile
        campaign.story_flags.add("knows_password")
        campaign.story_flags.add("hostile_reputation")
        avail_map2 = {a.choice.id: a for a in get_available_choices(node, campaign)}
        assert avail_map2["flag_only"].available is True
        assert avail_map2["flag_only"].unlocked_by_tag is not None
        assert avail_map2["not_if_hostile"].available is False

    def test_party_race_unlocks_special_choice(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data, race_id="high_elf")
        event = _sample_event()
        avail_map = {a.choice.id: a for a in get_available_choices(event.nodes["start"], campaign)}
        assert avail_map["race_only"].available is True
        assert avail_map["race_only"].unlocked_by_tag is not None

    def test_choices_requiring_only_non_playable_classes_are_hidden(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(game_data)
        event = _sample_event()

        ids = [a.choice.id for a in get_available_choices(event.nodes["start"], campaign)]
        assert "class_only" not in ids
        with pytest.raises(ValueError, match="not available"):
            resolve_choice(event, "start", "class_only", campaign, rng=FixedRandom([]))

    def test_tags_and_hints_name_only_playable_classes(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        assert playable_only(("bard", "rogue", "paladin", "cleric"), campaign) == (
            "rogue",
            "cleric",
        )

        node = game_data.events["wayside_shrine"].nodes["shrine_start"]
        tags = {
            a.choice.id: a.unlocked_by_tag for a in get_available_choices(node, campaign)
        }
        assert tags["consecrated_prayer"] == "CLERIC"


class TestCheckModeAndResolution:
    def test_get_check_mode_grants_advantage_for_class_race_or_flag(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(game_data)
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


def _resolution(outcome: EventOutcome) -> EventResolution:
    return EventResolution(
        choice_id="choice",
        actor_id="hero",
        check_result=None,
        outcome=outcome,
        applied_summary=(),
        combat_pool_id=outcome.trigger_combat_pool_id,
        next_node_id=outcome.next_node_id,
    )


def _combat_outcome(surrender_node: str | None = "crossroads_surrender") -> EventOutcome:
    return EventOutcome(
        next_node_id=None,
        outcome_text="Ambush!",
        trigger_combat_pool_id="goblin_ambush",
        on_victory_node_id="crossroads_victory",
        on_surrender_node_id=surrender_node,
    )


def _finished_combat(outcome: CombatOutcome, surrendered: str | None = None) -> CombatState:
    state = CombatState(combatants={}, turn_order=[])
    state.outcome = outcome
    state.surrendered_enemy_id = surrendered
    return state


class TestEventSession:
    def test_starts_at_the_entry_or_a_given_node(self, game_data: GameData) -> None:
        session = EventSession.start(game_data, "forest_crossroads")

        assert session.event.id == "forest_crossroads"
        assert session.current_node.id == "crossroads_start"
        assert session.is_complete is False
        other = EventSession.start(game_data, "forest_crossroads", "crossroads_parley")
        assert other.current_node.id == "crossroads_parley"

    @pytest.mark.parametrize(
        ("event_id", "node_id", "message"),
        [("nope", None, "event"), ("forest_crossroads", "nope", "node")],
    )
    def test_rejects_unknown_event_or_node(
        self, game_data: GameData, event_id: str, node_id: str | None, message: str
    ) -> None:
        with pytest.raises(ValueError, match=message):
            EventSession.start(game_data, event_id, node_id)

    def test_advances_between_nodes_and_completes(self, game_data: GameData) -> None:
        session = EventSession.start(game_data, "tavern_rumors")

        assert session.advance("tavern_prepared") is False
        assert session.current_node.id == "tavern_prepared"
        with pytest.raises(ValueError, match="nope"):
            session.advance("nope")

        assert session.advance(None) is True
        assert session.is_complete
        with pytest.raises(ValueError, match="complete"):
            session.advance("tavern_prepared")

    def test_apply_follows_the_next_node(self, game_data: GameData) -> None:
        session = EventSession.start(game_data, "tavern_rumors")
        outcome = EventOutcome(next_node_id="tavern_prepared", outcome_text="ok")

        assert session.apply(_resolution(outcome)) is False
        assert session.node_id == "tavern_prepared"

    @pytest.mark.parametrize(
        ("surrendered", "surrender_node", "expected"),
        [
            ("enemy_1", "crossroads_surrender", "crossroads_surrender"),
            (None, "crossroads_surrender", "crossroads_victory"),
            ("enemy_1", None, "crossroads_victory"),
        ],
    )
    def test_combat_waits_then_returns_to_victory_or_surrender(
        self,
        game_data: GameData,
        surrendered: str | None,
        surrender_node: str | None,
        expected: str,
    ) -> None:
        session = EventSession.start(game_data, "forest_crossroads")

        assert session.apply(_resolution(_combat_outcome(surrender_node))) is False
        assert session.node_id == "crossroads_start"

        completed = session.resolve_combat_return(
            _finished_combat(CombatOutcome.VICTORY, surrendered)
        )

        assert completed is False
        assert session.node_id == expected
        assert session.pending_victory_node_id is None
        assert session.pending_surrender_node_id is None

    def test_victory_without_a_return_node_completes(self, game_data: GameData) -> None:
        session = EventSession.start(game_data, "forest_crossroads")

        assert session.resolve_combat_return(_finished_combat(CombatOutcome.VICTORY)) is True
        assert session.is_complete

    def test_defeat_drops_the_pending_nodes_without_completing(
        self, game_data: GameData
    ) -> None:
        session = EventSession.start(game_data, "forest_crossroads")
        session.apply(_resolution(_combat_outcome()))

        assert session.resolve_combat_return(_finished_combat(CombatOutcome.DEFEAT)) is False
        assert session.node_id == "crossroads_start"
        assert session.pending_victory_node_id is None
