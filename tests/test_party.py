"""Unit tests for pure-Python campaign and Tavern party management."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.character_creation import build_player_character
from fenrigaard.core.combat import roll_encounter, start_combat
from fenrigaard.core.models import CombatOutcome, GameData
from fenrigaard.core.party import MAX_PARTY_SIZE, CampaignState, create_campaign
from fenrigaard.core.rules import AbilityScores
from fenrigaard.data_loader.loader import load_game_data

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DATA_DIR = REPO_ROOT / "data"


@pytest.fixture(scope="module")
def game_data() -> GameData:
    return load_game_data(REAL_DATA_DIR)


def _make_campaign(game_data: GameData, class_id: str = "fighter") -> CampaignState:
    player = build_player_character(
        name="Tav",
        race_id="human",
        class_id=class_id,
        base_abilities=AbilityScores(STR=15, DEX=14, CON=13, INT=12, WIS=10, CHA=8),
        data=game_data,
    )
    return create_campaign(player, game_data)


class TestCampaignCreationAndTavernRoster:
    def test_create_campaign_excludes_players_class_from_tavern(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data, class_id="wizard")

        assert len(campaign.active_party) == 1
        assert campaign.active_party[0].id == "player"
        assert len(campaign.tavern_companions) == 11
        assert all(c.class_id != "wizard" for c in campaign.tavern_companions)
        assert len({c.class_id for c in campaign.tavern_companions}) == 11
        assert campaign.victories == 0
        assert campaign.defeats == 0
        assert campaign.story_flags == set()
        assert campaign.can_embark() is False

    def test_story_flags_are_isolated_per_campaign(self, game_data: GameData) -> None:
        c1 = _make_campaign(game_data, class_id="fighter")
        c2 = _make_campaign(game_data, class_id="wizard")

        c1.story_flags.add("knows_ambush_spot")
        assert "knows_ambush_spot" in c1.story_flags
        assert "knows_ambush_spot" not in c2.story_flags


class TestRecruitDismissAndFullPartyGate:
    def test_cannot_embark_until_party_is_full_four_of_four(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)

        assert MAX_PARTY_SIZE == 4
        assert campaign.can_embark() is False
        with pytest.raises(ValueError, match="full|4"):
            campaign.prepare_combat_party()

        # Recruit 3 companions to reach 4/4
        to_recruit = [c.id for c in campaign.tavern_companions[:3]]
        for idx, cid in enumerate(to_recruit, start=2):
            recruited = campaign.recruit_companion(cid)
            assert recruited.id == cid
            assert len(campaign.active_party) == idx
            assert campaign.can_embark() is (idx == 4)

        assert len(campaign.tavern_companions) == 8
        assert campaign.can_embark() is True

        # Cannot recruit a 5th member
        fourth_id = campaign.tavern_companions[0].id
        with pytest.raises(ValueError, match="full"):
            campaign.recruit_companion(fourth_id)

    def test_recruit_rejects_unknown_or_already_recruited(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        first_id = campaign.tavern_companions[0].id
        campaign.recruit_companion(first_id)

        with pytest.raises(ValueError, match="already"):
            campaign.recruit_companion(first_id)

        with pytest.raises(ValueError, match="not found"):
            campaign.recruit_companion("nonexistent_companion")

    def test_dismiss_returns_companion_to_tavern_and_protects_player(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(game_data)
        first_id = campaign.tavern_companions[0].id
        campaign.recruit_companion(first_id)

        with pytest.raises(ValueError, match="player"):
            campaign.dismiss_companion(campaign.player.id)

        dismissed = campaign.dismiss_companion(first_id)
        assert dismissed.id == first_id
        assert len(campaign.active_party) == 1
        assert any(c.id == first_id for c in campaign.tavern_companions)

        with pytest.raises(ValueError, match="not in the active party"):
            campaign.dismiss_companion(first_id)


class TestLongRestAndCombatSync:
    def test_long_rest_restores_hp_and_clears_temp_ac_bonus(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        for comp in list(campaign.tavern_companions[:3]):
            campaign.recruit_companion(comp.id)

        for member in campaign.active_party:
            member.hp = 1
            member.temp_ac_bonus = 3

        campaign.long_rest()

        for member in campaign.active_party:
            assert member.hp == member.max_hp
            assert member.temp_ac_bonus == 0

    def test_prepare_combat_party_returns_isolated_copies(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        for comp in list(campaign.tavern_companions[:3]):
            campaign.recruit_companion(comp.id)

        combat_party = campaign.prepare_combat_party()
        assert len(combat_party) == 4
        assert [c.id for c in combat_party] == [c.id for c in campaign.active_party]
        for orig, copy in zip(campaign.active_party, combat_party, strict=True):
            assert copy is not orig
            assert copy.hp == orig.hp
            assert copy.temp_ac_bonus == 0

        combat_party[0].hp = 0
        assert campaign.active_party[0].hp == campaign.active_party[0].max_hp

    def test_apply_combat_results_updates_stats_and_stabilizes_fallen_members(
        self, game_data: GameData
    ) -> None:
        campaign = _make_campaign(game_data)
        for comp in list(campaign.tavern_companions[:3]):
            campaign.recruit_companion(comp.id)

        combat_party = campaign.prepare_combat_party()
        enemies = roll_encounter(game_data, random.Random(7))
        state = start_combat(combat_party, enemies, game_data, random.Random(7))

        # Simulate victory with one wounded and one fallen (0 HP) member
        state.outcome = CombatOutcome.VICTORY
        state.combatants[combat_party[0].id].hp = 3
        state.combatants[combat_party[1].id].hp = 0
        state.combatants[combat_party[1].id].temp_ac_bonus = 2

        campaign.apply_combat_results(state)

        assert campaign.victories == 1
        assert campaign.defeats == 0
        assert campaign.active_party[0].hp == 3
        assert campaign.active_party[1].hp == 1  # stabilized on return to Tavern
        assert campaign.active_party[1].temp_ac_bonus == 0

        # Simulate defeat
        combat_party_2 = campaign.prepare_combat_party()
        state2 = start_combat(combat_party_2, enemies, game_data, random.Random(9))
        state2.outcome = CombatOutcome.DEFEAT
        for member in combat_party_2:
            state2.combatants[member.id].hp = 0

        campaign.apply_combat_results(state2)
        assert campaign.victories == 1
        assert campaign.defeats == 1
        assert all(m.hp == 1 for m in campaign.active_party)
