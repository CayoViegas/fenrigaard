"""Unit tests for the pure-Python turn-based combat engine."""

from __future__ import annotations

import ast
import random
from pathlib import Path

import pytest

from fenrigaard.core.combat import (
    build_starter_party,
    get_active_combatant,
    resolve_action,
    start_combat,
    update_outcome,
)
from fenrigaard.core.models import (
    CombatEvent,
    CombatOutcome,
    CombatState,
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


def _act(
    state: CombatState,
    action_id: str,
    target_id: str,
    data: GameData,
    rng: random.Random,
) -> list[CombatEvent]:
    """Resolve the active combatant's action and settle the outcome; turns are not passed."""
    events = resolve_action(
        state,
        get_active_combatant(state),
        state.combatants[target_id],
        data.actions[action_id],
        rng,
    )
    update_outcome(state, events)
    return events


class TestStarterParty:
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

class TestInitiative:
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
        events = _act(state, "longsword_strike", "enemy", game_data, FixedRandom([11, 6]))
        assert enemy.hp == 12
        assert events[0].attack_roll is not None
        assert events[0].damage_roll is not None
        assert events[0].amount == 8

        # Enemy's turn: rolls 5 (+3 = 8 < AC 12) -> MISS
        state.current_turn_index = 1
        miss_events = _act(state, "club_smash", "hero", game_data, FixedRandom([5]))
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
        events = _act(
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

        events = _act(state, "longsword_strike", "target", game_data, FixedRandom([1]))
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

        events = _act(state, "magic_missile", "target", game_data, random.Random(5))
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
        events = _act(state, "cure_wounds", "cleric", game_data, FixedRandom([8]))
        assert cleric.hp == 12
        assert events[0].event_type == "heal"
        assert events[0].heal_roll is not None
        assert events[0].amount == 2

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
        events = _act(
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
        events = _act(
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
        events = _act(state, "magic_missile", "e_goblin", game_data, random.Random(5))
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
