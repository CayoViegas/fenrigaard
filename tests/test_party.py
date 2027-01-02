"""Unit tests for pure-Python campaign and party management."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from fenrigaard.core.character_creation import build_player_character
from fenrigaard.core.combat import start_combat
from fenrigaard.core.models import CombatOutcome, Combatant, GameData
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


class TestCampaignCreation:
    @pytest.mark.parametrize("leader_class", ["fighter", "rogue", "wizard", "cleric"])
    def test_create_campaign_builds_fixed_party_of_four(
        self, game_data: GameData, leader_class: str
    ) -> None:
        campaign = _make_campaign(game_data, class_id=leader_class)

        assert len(campaign.active_party) == MAX_PARTY_SIZE
        assert campaign.active_party[0] is campaign.player
        assert {m.class_id for m in campaign.active_party} == {
            "fighter",
            "rogue",
            "wizard",
            "cleric",
        }
        assert campaign.playable_classes == {"fighter", "rogue", "wizard", "cleric"}
        assert campaign.victories == 0
        assert campaign.defeats == 0
        assert campaign.story_flags == set()
        assert campaign.can_embark() is True

    def test_rogue_leader_replaces_the_rogue_companion(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data, class_id="rogue")

        assert [m.name for m in campaign.active_party] == ["Tav", "Aldric", "Lyra", "Bram"]

    def test_story_flags_are_isolated_per_campaign(self, game_data: GameData) -> None:
        c1 = _make_campaign(game_data, class_id="fighter")
        c2 = _make_campaign(game_data, class_id="wizard")

        c1.story_flags.add("knows_ambush_spot")
        assert "knows_ambush_spot" in c1.story_flags
        assert "knows_ambush_spot" not in c2.story_flags


class TestFullPartyGate:
    def test_combat_party_requires_four_members(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        campaign.active_party.pop()

        assert MAX_PARTY_SIZE == 4
        assert campaign.can_embark() is False
        with pytest.raises(ValueError, match="full"):
            campaign.prepare_combat_party()


class TestLongRestAndCombatSync:
    def test_long_rest_restores_hp_and_clears_temp_ac_bonus(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
        for member in campaign.active_party:
            member.hp = 1
            member.temp_ac_bonus = 3

        campaign.long_rest()

        for member in campaign.active_party:
            assert member.hp == member.max_hp
            assert member.temp_ac_bonus == 0

    def test_prepare_combat_party_returns_isolated_copies(self, game_data: GameData) -> None:
        campaign = _make_campaign(game_data)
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
        combat_party = campaign.prepare_combat_party()
        goblin = game_data.enemies["goblin"]
        enemies = [
            Combatant(
                id="enemy_1",
                name=goblin.name,
                team="enemy",
                sprite_id=goblin.sprite_id,
                max_hp=goblin.max_hp,
                hp=goblin.max_hp,
                ac=goblin.ac,
                abilities=goblin.abilities,
                action_ids=goblin.action_ids,
            )
        ]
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
        assert campaign.active_party[1].hp == 1  # stabilized after the fight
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
