"""Unit tests for the pure-Python turn-based combat engine."""

from __future__ import annotations

import ast
import random
from pathlib import Path

import pytest

from fenrigaard.core.combat import (
    build_starter_party,
    choose_enemy_action,
    get_active_combatant,
    get_valid_targets,
    perform_action,
    roll_encounter,
    start_combat,
)
from fenrigaard.core.models import (
    CombatOutcome,
    Combatant,
    GameData,
)
from fenrigaard.core.rules import AbilityScores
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


def _make_combatant(
    cid: str,
    name: str,
    team: str,
    *,
    hp: int = 20,
    max_hp: int = 20,
    ac: int = 12,
    abilities: AbilityScores | None = None,
    action_ids: tuple[str, ...] = ("longsword_strike",),
    attack_bonus: int | None = None,
) -> Combatant:
    return Combatant(
        id=cid,
        name=name,
        team=team,
        sprite_id=f"sprite_{cid}",
        max_hp=max_hp,
        hp=hp,
        ac=ac,
        abilities=abilities or AbilityScores(STR=14, DEX=12, CON=12, INT=10, WIS=14, CHA=10),
        action_ids=action_ids,
        attack_bonus=attack_bonus,
    )


class TestPartyAndEncounterGeneration:
    def test_build_starter_party_creates_four_distinct_heroes(self, game_data: GameData) -> None:
        party = build_starter_party(game_data)

        assert len(party) == 4
        assert {c.class_id for c in party} == {"fighter", "wizard", "rogue", "cleric"}
        assert {c.race_id for c in party} == {
            "human",
            "high_elf",
            "hill_dwarf",
            "lightfoot_halfling",
        }
        assert all(c.team == "party" for c in party)
        assert all(c.hp == c.max_hp and c.max_hp > 0 for c in party)

    def test_roll_encounter_is_deterministic_with_seed(self, game_data: GameData) -> None:
        first = roll_encounter(game_data, random.Random(42))
        second = roll_encounter(game_data, random.Random(42))

        assert len(first) >= 1
        assert [(e.id, e.template_id, e.name, e.max_hp) for e in first] == [
            (e.id, e.template_id, e.name, e.max_hp) for e in second
        ]
        assert all(e.team == "enemy" for e in first)
        assert len({e.id for e in first}) == len(first)

    def test_roll_encounter_supports_explicit_pool_and_rejects_unknown(
        self, game_data: GameData
    ) -> None:
        enemies = roll_encounter(game_data, random.Random(9), pool_id="crypt_patrol")
        assert 2 <= len(enemies) <= 3
        assert {e.template_id for e in enemies}.issubset({"skeleton", "giant_rat"})

        with pytest.raises(ValueError, match="unknown_pool"):
            roll_encounter(game_data, random.Random(9), pool_id="unknown_pool")


class TestInitiativeAndTargeting:
    def test_initiative_orders_highest_first_and_logs_rolls(self, game_data: GameData) -> None:
        hero = _make_combatant("hero", "Hero", "party", abilities=AbilityScores(DEX=14))  # +2
        goblin = _make_combatant("goblin", "Goblin", "enemy", abilities=AbilityScores(DEX=10))  # +0

        # hero rolls 5 (+2 = 7), goblin rolls 15 (+0 = 15) -> goblin goes first
        state = start_combat([hero], [goblin], game_data, FixedRandom([5, 15]))

        assert state.turn_order == ["goblin", "hero"]
        assert get_active_combatant(state).id == "goblin"
        assert state.round_number == 1
        assert state.outcome is CombatOutcome.ONGOING
        assert len(state.log) == 2
        assert all(ev.event_type == "initiative" for ev in state.log)

    def test_get_valid_targets_respects_target_side(self, game_data: GameData) -> None:
        hero1 = _make_combatant("h1", "Hero 1", "party")
        hero2 = _make_combatant("h2", "Hero 2", "party", hp=0)  # defeated
        enemy = _make_combatant("e1", "Goblin", "enemy")
        state = start_combat([hero1, hero2], [enemy], game_data, random.Random(1))

        attack_targets = get_valid_targets(state, hero1, game_data.actions["longsword_strike"])
        assert [c.id for c in attack_targets] == ["e1"]

        ally_targets = get_valid_targets(state, hero1, game_data.actions["cure_wounds"])
        assert [c.id for c in ally_targets] == ["h1"]

        self_targets = get_valid_targets(state, hero1, game_data.actions["second_wind"])
        assert [c.id for c in self_targets] == ["h1"]


class TestActionResolution:
    def test_attack_hit_and_miss_against_ac(self, game_data: GameData) -> None:
        hero = _make_combatant(
            "hero",
            "Hero",
            "party",
            abilities=AbilityScores(STR=14, DEX=16),  # STR +2, prof +2 => +4 to hit
            action_ids=("longsword_strike",),
        )
        enemy = _make_combatant(
            "enemy",
            "Orc",
            "enemy",
            hp=20,
            max_hp=20,
            ac=15,
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
            attack_bonus=3,
        )
        # Initiative: hero 15, enemy 5 -> hero first
        state = start_combat([hero], [enemy], game_data, FixedRandom([15, 5]))

        # Hero rolls 11 (+4 = 15 >= AC 15) -> HIT; damage 1d8 rolls 6 (+2 STR = 8)
        events = perform_action(state, "longsword_strike", "enemy", game_data, FixedRandom([11, 6]))
        assert enemy.hp == 12
        assert events[0].attack_roll is not None
        assert events[0].damage_roll is not None
        assert events[0].amount == 8

        # Enemy's turn: rolls 5 (+3 = 8 < AC 12) -> MISS
        miss_events = perform_action(state, "club_smash", "hero", game_data, FixedRandom([5]))
        assert hero.hp == 20
        assert miss_events[0].event_type == "attack_miss"
        assert miss_events[0].amount == 0

    def test_natural_20_auto_hits_and_doubles_damage_dice(self, game_data: GameData) -> None:
        hero = _make_combatant(
            "hero",
            "Hero",
            "party",
            abilities=AbilityScores(STR=14, DEX=16),
            action_ids=("longsword_strike",),
        )
        tank = _make_combatant(
            "tank",
            "Armored Foe",
            "enemy",
            hp=30,
            max_hp=30,
            ac=99,  # unreachable normally
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
        )
        state = start_combat([hero], [tank], game_data, FixedRandom([18, 2]))

        # Nat 20 auto-hits AC 99; 1d8 doubled -> 2d8 (rolls 7 and 5) + 2 STR = 14
        events = perform_action(
            state, "longsword_strike", "tank", game_data, FixedRandom([20, 7, 5])
        )
        assert tank.hp == 16
        assert events[0].attack_roll is not None
        assert events[0].attack_roll.is_critical_hit is True
        assert events[0].damage_roll is not None
        assert len(events[0].damage_roll.rolls) == 2
        assert events[0].amount == 14

    def test_natural_1_auto_misses_even_against_low_ac(self, game_data: GameData) -> None:
        hero = _make_combatant(
            "hero",
            "Hero",
            "party",
            abilities=AbilityScores(STR=20, DEX=16),  # +7 to hit
            action_ids=("longsword_strike",),
        )
        target = _make_combatant(
            "target",
            "Slime",
            "enemy",
            hp=10,
            max_hp=10,
            ac=1,
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
        )
        state = start_combat([hero], [target], game_data, FixedRandom([18, 2]))

        events = perform_action(state, "longsword_strike", "target", game_data, FixedRandom([1]))
        assert target.hp == 10
        assert events[0].event_type == "attack_miss"
        assert events[0].attack_roll is not None
        assert events[0].attack_roll.is_critical_miss is True

    def test_auto_hit_skips_attack_roll(self, game_data: GameData) -> None:
        wizard = _make_combatant(
            "wiz",
            "Wizard",
            "party",
            abilities=AbilityScores(INT=16, DEX=16),
            action_ids=("magic_missile",),
        )
        target = _make_combatant(
            "target",
            "Knight",
            "enemy",
            hp=30,
            max_hp=30,
            ac=99,
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
        )
        state = start_combat([wizard], [target], game_data, FixedRandom([18, 2]))

        events = perform_action(state, "magic_missile", "target", game_data, random.Random(5))
        assert events[0].attack_roll is None
        assert events[0].damage_roll is not None
        assert events[0].amount > 0
        assert target.hp == 30 - events[0].amount

    def test_heal_clamps_to_max_hp(self, game_data: GameData) -> None:
        cleric = _make_combatant(
            "cleric",
            "Cleric",
            "party",
            hp=10,
            max_hp=12,
            abilities=AbilityScores(WIS=16, DEX=16),  # WIS +3
            action_ids=("cure_wounds",),
        )
        enemy = _make_combatant(
            "enemy",
            "Goblin",
            "enemy",
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
        )
        state = start_combat([cleric], [enemy], game_data, FixedRandom([18, 2]))

        # Cure wounds rolls 8 + 3 = 11, but cleric only missing 2 HP -> clamped to 12
        events = perform_action(state, "cure_wounds", "cleric", game_data, FixedRandom([8]))
        assert cleric.hp == 12
        assert events[0].event_type == "heal"
        assert events[0].heal_roll is not None
        assert events[0].amount == 2

    def test_defend_adds_temp_ac_bonus_and_expires_on_next_turn(self, game_data: GameData) -> None:
        wizard = _make_combatant(
            "wiz",
            "Wizard",
            "party",
            ac=12,
            abilities=AbilityScores(DEX=16),
            action_ids=("arcane_ward", "fire_bolt"),
        )
        enemy = _make_combatant(
            "enemy",
            "Bandit",
            "enemy",
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
            attack_bonus=2,
        )
        state = start_combat([wizard], [enemy], game_data, FixedRandom([18, 2]))

        ward_bonus = game_data.actions["arcane_ward"].ac_bonus
        perform_action(state, "arcane_ward", "wiz", game_data, FixedRandom([]))
        assert wizard.temp_ac_bonus == ward_bonus
        assert wizard.effective_ac == 12 + ward_bonus

        # Enemy attacks wizard (rolls 10 + 2 = 12, which misses boosted AC)
        events = perform_action(state, "club_smash", "wiz", game_data, FixedRandom([10]))
        assert events[0].event_type == "attack_miss"
        # Turn has now wrapped back to wizard -> defend bonus expired
        assert get_active_combatant(state).id == "wiz"
        assert state.round_number == 2
        assert wizard.temp_ac_bonus == 0
        assert wizard.effective_ac == 12

    def test_invalid_action_or_target_raises_value_error(self, game_data: GameData) -> None:
        hero = _make_combatant("h1", "Hero", "party", action_ids=("longsword_strike",))
        enemy = _make_combatant("e1", "Goblin", "enemy", action_ids=("club_smash",))
        state = start_combat([hero], [enemy], game_data, FixedRandom([18, 2]))

        with pytest.raises(ValueError):
            perform_action(state, "fire_bolt", "e1", game_data, random.Random(1))
        with pytest.raises(ValueError):
            perform_action(state, "longsword_strike", "h1", game_data, random.Random(1))


class TestEnemyAIAndFullCombat:
    def test_choose_enemy_action_returns_valid_pair(self, game_data: GameData) -> None:
        hero = _make_combatant("h1", "Hero", "party", abilities=AbilityScores(DEX=8))
        enemy = _make_combatant(
            "e1",
            "Goblin",
            "enemy",
            abilities=AbilityScores(DEX=16),
            action_ids=("scimitar_slash",),
        )
        state = start_combat([hero], [enemy], game_data, FixedRandom([2, 18]))

        action_id, target_id = choose_enemy_action(state, game_data, random.Random(7))
        assert action_id == "scimitar_slash"
        assert target_id == "h1"

    def test_full_combat_reaches_victory(self, game_data: GameData) -> None:
        party = build_starter_party(game_data)
        weak_enemy = _make_combatant(
            "weak_rat",
            "Giant Rat",
            "enemy",
            hp=3,
            max_hp=3,
            ac=10,
            abilities=AbilityScores(DEX=8),
            action_ids=("rat_bite",),
            attack_bonus=1,
        )
        rng = random.Random(101)
        state = start_combat(party, [weak_enemy], game_data, rng)

        turns = 0
        while state.outcome is CombatOutcome.ONGOING and turns < 50:
            actor = get_active_combatant(state)
            if actor.team == "party":
                action_id = actor.action_ids[0]
                action = game_data.actions[action_id]
                targets = get_valid_targets(state, actor, action)
                perform_action(state, action_id, targets[0].id, game_data, rng)
            else:
                action_id, target_id = choose_enemy_action(state, game_data, rng)
                perform_action(state, action_id, target_id, game_data, rng)
            turns += 1

        assert state.outcome is CombatOutcome.VICTORY
        assert not weak_enemy.is_alive

        with pytest.raises(ValueError, match="already ended"):
            perform_action(state, "longsword_strike", "weak_rat", game_data, rng)

    def test_full_combat_reaches_defeat(self, game_data: GameData) -> None:
        fragile_hero = _make_combatant(
            "fragile",
            "Fragile Hero",
            "party",
            hp=2,
            max_hp=2,
            ac=8,
            abilities=AbilityScores(STR=8, DEX=8),
            action_ids=("longsword_strike",),
        )
        boss_orc = _make_combatant(
            "boss",
            "Orc Warchief",
            "enemy",
            hp=60,
            max_hp=60,
            ac=18,
            abilities=AbilityScores(STR=18, DEX=14),
            action_ids=("greataxe_cleave",),
            attack_bonus=10,
        )
        rng = random.Random(202)
        state = start_combat([fragile_hero], [boss_orc], game_data, rng)

        turns = 0
        while state.outcome is CombatOutcome.ONGOING and turns < 50:
            actor = get_active_combatant(state)
            if actor.team == "party":
                perform_action(state, "longsword_strike", "boss", game_data, rng)
            else:
                action_id, target_id = choose_enemy_action(state, game_data, rng)
                perform_action(state, action_id, target_id, game_data, rng)
            turns += 1

        assert state.outcome is CombatOutcome.DEFEAT
        assert not fragile_hero.is_alive


class TestLastStandingEnemySurrender:
    def test_designated_last_enemy_surrenders_at_one_hp_and_ends_combat_in_victory(
        self, game_data: GameData
    ) -> None:
        hero = _make_combatant(
            "hero",
            "Hero",
            "party",
            abilities=AbilityScores(STR=16, DEX=16),
            action_ids=("longsword_strike",),
        )
        goblin = _make_combatant(
            "e_goblin",
            "Goblin",
            "enemy",
            hp=4,
            max_hp=7,
            ac=10,
            abilities=AbilityScores(DEX=8),
            action_ids=("scimitar_slash",),
        )
        goblin.template_id = "goblin"

        state = start_combat(
            [hero],
            [goblin],
            game_data,
            FixedRandom([18, 2]),
            surrender_enemy_id="goblin",
        )
        assert state.surrender_enemy_id == "goblin"

        # Attack roll 15 (hit) + damage roll 8 (+3 STR = 11 > 4 HP)
        events = perform_action(
            state, "longsword_strike", "e_goblin", game_data, FixedRandom([15, 8])
        )
        assert goblin.hp == 1
        assert state.surrendered_enemy_id == "e_goblin"
        assert state.outcome is CombatOutcome.VICTORY
        event_types = [ev.event_type for ev in events]
        assert "enemy_surrender" in event_types
        assert "defeated" not in event_types
        assert "combat_end" in event_types

    def test_designated_enemy_dies_normally_when_other_enemies_are_still_alive(
        self, game_data: GameData
    ) -> None:
        hero = _make_combatant(
            "hero",
            "Hero",
            "party",
            abilities=AbilityScores(STR=16, DEX=16),
            action_ids=("longsword_strike",),
        )
        goblin = _make_combatant(
            "e_goblin",
            "Goblin",
            "enemy",
            hp=4,
            max_hp=7,
            ac=10,
            abilities=AbilityScores(DEX=8),
            action_ids=("scimitar_slash",),
        )
        goblin.template_id = "goblin"
        bandit = _make_combatant(
            "e_bandit",
            "Bandit",
            "enemy",
            hp=11,
            max_hp=11,
            ac=12,
            abilities=AbilityScores(DEX=8),
            action_ids=("club_smash",),
        )
        bandit.template_id = "bandit"

        state = start_combat(
            [hero],
            [goblin, bandit],
            game_data,
            FixedRandom([18, 2, 1]),
            surrender_enemy_id="goblin",
        )

        # Goblin is killed while bandit is still alive -> normal death at 0 HP
        events = perform_action(
            state, "longsword_strike", "e_goblin", game_data, FixedRandom([15, 8])
        )
        assert goblin.hp == 0
        assert state.surrendered_enemy_id is None
        assert state.outcome is CombatOutcome.ONGOING
        event_types = [ev.event_type for ev in events]
        assert "defeated" in event_types
        assert "enemy_surrender" not in event_types

    def test_auto_hit_attack_also_triggers_last_standing_surrender(
        self, game_data: GameData
    ) -> None:
        wizard = _make_combatant(
            "wiz",
            "Wizard",
            "party",
            abilities=AbilityScores(INT=16, DEX=16),
            action_ids=("magic_missile",),
        )
        goblin = _make_combatant(
            "e_goblin",
            "Goblin",
            "enemy",
            hp=2,
            max_hp=7,
            ac=14,
            abilities=AbilityScores(DEX=8),
            action_ids=("scimitar_slash",),
        )
        goblin.template_id = "goblin"

        state = start_combat(
            [wizard],
            [goblin],
            game_data,
            FixedRandom([18, 2]),
            surrender_enemy_id="goblin",
        )
        events = perform_action(state, "magic_missile", "e_goblin", game_data, random.Random(5))
        assert goblin.hp == 1
        assert state.surrendered_enemy_id == "e_goblin"
        assert state.outcome is CombatOutcome.VICTORY
        assert any(ev.event_type == "enemy_surrender" for ev in events)


def test_core_and_data_loader_have_zero_pygame_imports() -> None:
    for subdir in ("core", "data_loader"):
        pkg_dir = REPO_ROOT / "src" / "fenrigaard" / subdir
        py_files = list(pkg_dir.glob("*.py"))
        assert py_files, f"Expected Python modules under src/fenrigaard/{subdir}/"

        for py_file in py_files:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not alias.name.startswith("pygame"), (
                            f"Forbidden pygame import in {py_file}"
                        )
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    assert not module.startswith("pygame"), (
                        f"Forbidden pygame import in {py_file}"
                    )
