"""Unit tests for D&D 5e ability rules, skill checks, core models, and pygame isolation."""

from __future__ import annotations

import ast
import random
from pathlib import Path

import pytest

from fenrigaard.core.dice import RollMode
from fenrigaard.core.models import (
    Action,
    ActionType,
    CharacterClass,
    Combatant,
    CombatEvent,
    CombatOutcome,
    CombatState,
    EncounterEntry,
    EncounterPool,
    EnemyTemplate,
    GameData,
    Race,
    TargetSide,
)
from fenrigaard.core.rules import (
    Ability,
    AbilityScores,
    CheckResult,
    proficiency_bonus,
    skill_check,
)


class TestAbilityScores:
    @pytest.mark.parametrize(
        ("score", "expected_mod"),
        [
            (1, -5),
            (8, -1),
            (9, -1),
            (10, 0),
            (11, 0),
            (12, 1),
            (13, 1),
            (15, 2),
            (18, 4),
            (20, 5),
        ],
    )
    def test_modifier_uses_dnd5e_floor_formula(self, score: int, expected_mod: int) -> None:
        scores = AbilityScores(STR=score)
        assert scores.modifier(Ability.STR) == expected_mod

    def test_all_six_abilities_accessible(self) -> None:
        scores = AbilityScores(STR=16, DEX=14, CON=12, INT=10, WIS=8, CHA=6)
        assert scores.modifier(Ability.STR) == 3
        assert scores.modifier(Ability.DEX) == 2
        assert scores.modifier(Ability.CON) == 1
        assert scores.modifier(Ability.INT) == 0
        assert scores.modifier(Ability.WIS) == -1
        assert scores.modifier(Ability.CHA) == -2

    def test_with_bonuses_returns_adjusted_copy(self) -> None:
        base = AbilityScores(STR=14, DEX=12, CON=10)
        boosted = base.with_bonuses({Ability.STR: 2, Ability.CON: 1})
        assert boosted.STR == 16
        assert boosted.DEX == 12
        assert boosted.CON == 11
        assert base.STR == 14


class TestProficiencyBonus:
    @pytest.mark.parametrize(
        ("level", "expected"),
        [
            (1, 2),
            (4, 2),
            (5, 3),
            (8, 3),
            (9, 4),
            (12, 4),
            (13, 5),
            (16, 5),
            (17, 6),
            (20, 6),
        ],
    )
    def test_dnd5e_proficiency_scaling(self, level: int, expected: int) -> None:
        assert proficiency_bonus(level) == expected

    @pytest.mark.parametrize("bad_level", [0, -1, -5])
    def test_rejects_level_below_one(self, bad_level: int) -> None:
        with pytest.raises(ValueError):
            proficiency_bonus(bad_level)


class TestSkillCheck:
    def test_deterministic_check_with_proficiency_and_bonus(self) -> None:
        scores = AbilityScores(DEX=16)  # +3
        first = skill_check(
            scores,
            Ability.DEX,
            dc=15,
            proficient=True,
            level=5,  # +3
            bonus=1,
            rng=random.Random(123),
        )
        second = skill_check(
            scores,
            Ability.DEX,
            dc=15,
            proficient=True,
            level=5,
            bonus=1,
            rng=random.Random(123),
        )

        assert isinstance(first, CheckResult)
        assert first == second
        assert first.ability is Ability.DEX
        assert first.dc == 15
        assert first.modifier == 3
        assert first.proficiency == 3
        assert first.total == first.roll_result.total + 3 + 3 + 1
        assert first.success == (first.total >= 15)

    def test_skill_check_critical_flags_and_advantage(self) -> None:
        class FixedRandom(random.Random):
            def __init__(self, values: list[int]) -> None:
                super().__init__(0)
                self._values = iter(values)

            def randint(self, a: int, b: int) -> int:
                return next(self._values)

        scores = AbilityScores(WIS=12)  # +1
        crit = skill_check(
            scores,
            Ability.WIS,
            dc=15,
            mode=RollMode.ADVANTAGE,
            rng=FixedRandom([3, 20]),
        )
        assert crit.roll_result.kept_rolls == (20,)
        assert crit.total == 21
        assert crit.success is True
        assert crit.is_critical_success is True
        assert crit.is_critical_failure is False

        fumble = skill_check(
            scores,
            Ability.WIS,
            dc=15,
            mode=RollMode.DISADVANTAGE,
            rng=FixedRandom([18, 1]),
        )
        assert fumble.roll_result.kept_rolls == (1,)
        assert fumble.total == 2
        assert fumble.success is False
        assert fumble.is_critical_success is False
        assert fumble.is_critical_failure is True

    def test_skill_check_rejects_invalid_level(self) -> None:
        with pytest.raises(ValueError):
            skill_check(AbilityScores(), Ability.STR, dc=10, level=0, rng=random.Random(1))


class TestCoreModels:
    def test_models_construct_and_carry_sprite_ids(self) -> None:
        race = Race(id="human", name="Human", ability_bonuses={Ability.STR: 1})
        action = Action(
            id="longsword",
            name="Longsword",
            action_type=ActionType.ATTACK,
            target_side=TargetSide.ENEMY,
            ability=Ability.STR,
            damage_dice="1d8",
        )
        char_class = CharacterClass(
            id="fighter",
            name="Fighter",
            sprite_id="class_fighter",
            hit_die=10,
            base_ac=16,
            base_abilities=AbilityScores(STR=16, CON=14),
            proficient_abilities=(Ability.STR, Ability.CON),
            action_ids=("longsword",),
        )
        enemy_tpl = EnemyTemplate(
            id="goblin",
            name="Goblin",
            sprite_id="enemy_goblin",
            max_hp=7,
            ac=15,
            abilities=AbilityScores(DEX=14),
            attack_bonus=4,
            action_ids=("longsword",),
            cr=0.25,
        )
        pool = EncounterPool(
            id="starter",
            name="Starter Ambush",
            min_enemies=1,
            max_enemies=3,
            entries=(EncounterEntry(enemy_id="goblin", min_count=1, max_count=2, weight=1),),
        )
        combatant = Combatant(
            id="hero_1",
            name="Aldric",
            team="party",
            sprite_id=char_class.sprite_id,
            max_hp=12,
            hp=12,
            ac=16,
            abilities=char_class.base_abilities,
            action_ids=char_class.action_ids,
            temp_ac_bonus=2,
        )
        event = CombatEvent(round_number=1, event_type="init", message="Combat begins.")
        state = CombatState(
            combatants={combatant.id: combatant},
            turn_order=[combatant.id],
            log=[event],
        )
        data = GameData(
            races={race.id: race},
            classes={char_class.id: char_class},
            actions={action.id: action},
            enemies={enemy_tpl.id: enemy_tpl},
            encounters={pool.id: pool},
        )

        assert combatant.is_alive is True
        assert combatant.effective_ac == 18
        assert state.outcome is CombatOutcome.ONGOING
        assert data.classes["fighter"].sprite_id == "class_fighter"
        assert data.enemies["goblin"].sprite_id == "enemy_goblin"


def test_core_modules_do_not_import_pygame() -> None:
    core_dir = Path(__file__).resolve().parents[1] / "src" / "fenrigaard" / "core"
    py_files = list(core_dir.glob("*.py"))
    assert py_files, "Expected Python modules under src/fenrigaard/core/"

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
