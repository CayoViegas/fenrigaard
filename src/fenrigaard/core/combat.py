"""Combat rules independent of position: initiative, action resolution, and outcomes.

Turns, movement, reach, and targeting live in `core.turns`.
"""

from __future__ import annotations

import random

from fenrigaard.core.dice import parse_dice, roll, roll_damage
from fenrigaard.core.models import (
    Action,
    ActionType,
    Combatant,
    CombatEvent,
    CombatOutcome,
    CombatState,
    GameData,
)
from fenrigaard.core.rules import Ability, proficiency_bonus

_STARTER_PARTY_PRESETS: tuple[tuple[str, str, str, str], ...] = (
    ("party_fighter", "Aldric", "fighter", "human"),
    ("party_wizard", "Lyra", "wizard", "high_elf"),
    ("party_rogue", "Pip", "rogue", "lightfoot_halfling"),
    ("party_cleric", "Bram", "cleric", "hill_dwarf"),
)


def _format_signed(value: int) -> str:
    return f"+{value}" if value >= 0 else str(value)


def _combine_dice_with_bonus(expression: str, extra_bonus: int) -> str:
    count, sides, modifier = parse_dice(expression)
    total_mod = modifier + extra_bonus
    if total_mod == 0:
        return f"{count}d{sides}"
    return f"{count}d{sides}{_format_signed(total_mod)}"


def _compute_attack_bonus(actor: Combatant, action: Action) -> int:
    if action.attack_bonus_override is not None:
        return action.attack_bonus_override
    if actor.attack_bonus is not None:
        return actor.attack_bonus
    ability_mod = actor.abilities.modifier(action.ability) if action.ability is not None else 0
    return proficiency_bonus(actor.level) + ability_mod


def build_starter_party(data: GameData) -> list[Combatant]:
    """Build the 4-member starter party from loaded class and race registries."""
    party: list[Combatant] = []
    for cid, name, class_id, race_id in _STARTER_PARTY_PRESETS:
        if class_id not in data.classes:
            raise ValueError(f"Starter class '{class_id}' is missing from loaded game data.")
        if race_id not in data.races:
            raise ValueError(f"Starter race '{race_id}' is missing from loaded game data.")

        char_class = data.classes[class_id]
        race = data.races[race_id]
        abilities = char_class.base_abilities.with_bonuses(race.ability_bonuses)
        max_hp = max(1, char_class.hit_die + abilities.modifier(Ability.CON) + race.hp_bonus)

        party.append(
            Combatant(
                id=cid,
                name=name,
                team="party",
                sprite_id=char_class.sprite_id,
                max_hp=max_hp,
                hp=max_hp,
                ac=char_class.base_ac,
                abilities=abilities,
                action_ids=char_class.action_ids,
                level=1,
                race_id=race.id,
                class_id=char_class.id,
            )
        )
    return party


def start_combat(
    party: list[Combatant],
    enemies: list[Combatant],
    data: GameData,
    rng: random.Random,
    surrender_enemy_id: str | None = None,
) -> CombatState:
    """Roll initiative for all combatants and initialize a new `CombatState`."""
    del data  # Reserved for future combat-start hooks.
    if not party:
        raise ValueError("Cannot start combat without at least one party member.")
    if not enemies:
        raise ValueError("Cannot start combat without at least one enemy.")

    combatants: dict[str, Combatant] = {}
    ordered_input = [*party, *enemies]
    for combatant in ordered_input:
        if combatant.id in combatants:
            raise ValueError(f"Duplicate combatant id '{combatant.id}'.")
        combatant.temp_ac_bonus = 0
        combatants[combatant.id] = combatant

    initiative_rows: list[tuple[int, int, str, CombatEvent]] = []
    for combatant in ordered_input:
        dex_mod = combatant.abilities.modifier(Ability.DEX)
        init_expr = _combine_dice_with_bonus("1d20", dex_mod)
        init_roll = roll(init_expr, rng=rng)
        event = CombatEvent(
            round_number=1,
            event_type="initiative",
            message=(
                f"{combatant.name} rolls initiative: "
                f"d20({init_roll.kept_rolls[0]}) {_format_signed(dex_mod)} = {init_roll.total}."
            ),
            actor_id=combatant.id,
            attack_roll=init_roll,
            amount=init_roll.total,
        )
        initiative_rows.append((init_roll.total, dex_mod, combatant.id, event))

    initiative_rows.sort(key=lambda row: (-row[0], -row[1], row[2]))
    turn_order = [row[2] for row in initiative_rows]
    log = [row[3] for row in initiative_rows]

    state = CombatState(
        combatants=combatants,
        turn_order=turn_order,
        current_turn_index=0,
        round_number=1,
        outcome=CombatOutcome.ONGOING,
        log=log,
        surrender_enemy_id=surrender_enemy_id,
    )
    update_outcome(state, state.log)
    if state.outcome is CombatOutcome.ONGOING and not get_active_combatant(state).is_alive:
        _advance_turn(state)
    return state


def get_active_combatant(state: CombatState) -> Combatant:
    """Return the combatant whose turn is currently active."""
    return state.combatants[state.turn_order[state.current_turn_index]]


def update_outcome(state: CombatState, events: list[CombatEvent]) -> None:
    """End the fight on a surrender, a fallen party, or no enemy left standing."""
    if state.surrendered_enemy_id is not None:
        state.outcome = CombatOutcome.VICTORY
        events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="combat_end",
                message="Victory! The last enemy has surrendered.",
            )
        )
        return

    party_alive = any(c.is_alive for c in state.combatants.values() if c.team == "party")
    enemies_alive = any(c.is_alive for c in state.combatants.values() if c.team == "enemy")

    if not party_alive:
        state.outcome = CombatOutcome.DEFEAT
        events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="combat_end",
                message="Defeat! The party has fallen.",
            )
        )
    elif not enemies_alive:
        state.outcome = CombatOutcome.VICTORY
        events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="combat_end",
                message="Victory! All enemies have been defeated.",
            )
        )


def _should_surrender(state: CombatState, target: Combatant) -> bool:
    """Return True when `target` is the designated last-standing enemy."""
    if target.team != "enemy" or state.surrender_enemy_id is None:
        return False
    if target.template_id != state.surrender_enemy_id:
        return False
    return not any(
        other.is_alive
        for other in state.combatants.values()
        if other.team == "enemy" and other.id != target.id
    )


def _apply_damage_and_check_defeat(
    state: CombatState,
    actor: Combatant,
    target: Combatant,
    action: Action,
    damage_total: int,
    new_events: list[CombatEvent],
) -> None:
    """Apply lethal/non-lethal damage and emit `enemy_surrender` or `defeated`."""
    if target.hp - damage_total <= 0 and _should_surrender(state, target):
        target.hp = 1
        state.surrendered_enemy_id = target.id
        state.outcome = CombatOutcome.VICTORY
        new_events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="enemy_surrender",
                message=f"{target.name} drops their weapon and surrenders at 1 HP!",
                actor_id=actor.id,
                target_id=target.id,
                action_id=action.id,
            )
        )
        return

    target.hp = max(0, target.hp - damage_total)
    if not target.is_alive:
        new_events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="defeated",
                message=f"{target.name} is defeated!",
                actor_id=actor.id,
                target_id=target.id,
                action_id=action.id,
            )
        )


def _advance_turn(state: CombatState) -> None:
    total = len(state.turn_order)
    for _ in range(total):
        next_index = state.current_turn_index + 1
        if next_index >= total:
            next_index = 0
            state.round_number += 1
        state.current_turn_index = next_index
        next_actor = get_active_combatant(state)
        if next_actor.is_alive:
            next_actor.temp_ac_bonus = 0
            return


def resolve_action(
    state: CombatState,
    actor: Combatant,
    target: Combatant,
    action: Action,
    rng: random.Random,
    *,
    attack_modifier: int = 0,
    ac_modifier: int = 0,
    notes: tuple[str, ...] = (),
) -> list[CombatEvent]:
    """Roll and apply one already validated action, without touching turns or the log.

    The modifiers adjust a rolled attack (positional rules); `notes` explains them.
    """
    new_events: list[CombatEvent] = []
    suffix = f" ({', '.join(notes)})" if notes else ""

    if action.action_type is ActionType.ATTACK:
        assert action.damage_dice is not None
        ability_mod = (
            actor.abilities.modifier(action.ability)
            if (action.ability is not None and not action.auto_hit)
            else 0
        )
        damage_expr = _combine_dice_with_bonus(action.damage_dice, ability_mod)

        if action.auto_hit:
            damage_roll = roll_damage(damage_expr, rng=rng, critical=False)
            new_events.append(
                CombatEvent(
                    round_number=state.round_number,
                    event_type="attack_hit",
                    message=(
                        f"{actor.name} casts {action.name} on {target.name} (auto-hit) "
                        f"for {damage_roll.total} damage ({damage_roll.expression})."
                    ),
                    actor_id=actor.id,
                    target_id=target.id,
                    action_id=action.id,
                    attack_roll=None,
                    damage_roll=damage_roll,
                    amount=damage_roll.total,
                )
            )
            _apply_damage_and_check_defeat(
                state, actor, target, action, damage_roll.total, new_events
            )
        else:
            atk_bonus = _compute_attack_bonus(actor, action) + attack_modifier
            atk_expr = _combine_dice_with_bonus("1d20", atk_bonus)
            attack_roll = roll(atk_expr, rng=rng)
            target_ac = target.effective_ac + ac_modifier
            is_crit = attack_roll.is_critical_hit
            hits = is_crit or (
                not attack_roll.is_critical_miss and attack_roll.total >= target_ac
            )

            if hits:
                damage_roll = roll_damage(damage_expr, rng=rng, critical=is_crit)
                crit_label = "CRITICAL HIT! " if is_crit else ""
                new_events.append(
                    CombatEvent(
                        round_number=state.round_number,
                        event_type="attack_crit" if is_crit else "attack_hit",
                        message=(
                            f"{crit_label}{actor.name} uses {action.name} on {target.name}: "
                            f"d20({attack_roll.kept_rolls[0]}){_format_signed(atk_bonus)}="
                            f"{attack_roll.total} vs AC {target_ac}{suffix} -> "
                            f"{damage_roll.total} damage."
                        ),
                        actor_id=actor.id,
                        target_id=target.id,
                        action_id=action.id,
                        attack_roll=attack_roll,
                        target_ac=target_ac,
                        damage_roll=damage_roll,
                        amount=damage_roll.total,
                    )
                )
                _apply_damage_and_check_defeat(
                    state, actor, target, action, damage_roll.total, new_events
                )
            else:
                fumble_label = "CRITICAL MISS! " if attack_roll.is_critical_miss else ""
                new_events.append(
                    CombatEvent(
                        round_number=state.round_number,
                        event_type="attack_miss",
                        message=(
                            f"{fumble_label}{actor.name} misses {target.name} with {action.name}: "
                            f"d20({attack_roll.kept_rolls[0]}){_format_signed(atk_bonus)}="
                            f"{attack_roll.total} vs AC {target_ac}{suffix}."
                        ),
                        actor_id=actor.id,
                        target_id=target.id,
                        action_id=action.id,
                        attack_roll=attack_roll,
                        target_ac=target_ac,
                        amount=0,
                    )
                )

    elif action.action_type is ActionType.HEAL:
        assert action.heal_dice is not None
        ability_mod = actor.abilities.modifier(action.ability) if action.ability is not None else 0
        heal_expr = _combine_dice_with_bonus(action.heal_dice, ability_mod)
        heal_roll = roll_damage(heal_expr, rng=rng, critical=False)
        previous_hp = target.hp
        target.hp = min(target.max_hp, target.hp + heal_roll.total)
        actual_healed = target.hp - previous_hp
        new_events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="heal",
                message=(
                    f"{actor.name} uses {action.name} on {target.name}, "
                    f"restoring {actual_healed} HP ({target.hp}/{target.max_hp})."
                ),
                actor_id=actor.id,
                target_id=target.id,
                action_id=action.id,
                heal_roll=heal_roll,
                amount=actual_healed,
            )
        )

    elif action.action_type is ActionType.DEFEND:
        actor.temp_ac_bonus = action.ac_bonus
        new_events.append(
            CombatEvent(
                round_number=state.round_number,
                event_type="defend",
                message=(
                    f"{actor.name} uses {action.name}, gaining +{action.ac_bonus} AC "
                    f"(AC {actor.effective_ac}) until next turn."
                ),
                actor_id=actor.id,
                target_id=actor.id,
                action_id=action.id,
                amount=action.ac_bonus,
            )
        )

    return new_events
