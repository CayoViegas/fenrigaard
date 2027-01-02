"""Map and terrain JSON loader with validation.

This is the only module that knows the map file format.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fenrigaard.core.grid import Cover, GridMap, Position, Tile
from fenrigaard.core.maps import (
    SERVICES,
    Behavior,
    EncounterDef,
    EnemyPlacement,
    EventRef,
    ExitDef,
    MapData,
    NpcDef,
    ParticipantDef,
    TriggerDef,
)
from fenrigaard.core.models import GameData, NarrativeEvent
from fenrigaard.data_loader.loader import (
    _parse_str_tuple,
    _read_json_list,
    _require_int,
    _require_str,
)

_DIGITS = "0123456789"


def load_maps(
    data_dir: Path,
    events: Mapping[str, NarrativeEvent],
    game_data: GameData | None = None,
) -> dict[str, MapData]:
    """Load every `maps/*.json` and validate the links between maps, events, and fights.

    `game_data` resolves encounter, enemy, and creature ids; maps with encounters need it.
    """
    base_dir = Path(data_dir)
    maps = {
        path.stem: load_map(base_dir, path.stem)
        for path in sorted((base_dir / "maps").glob("*.json"))
    }
    for map_data in maps.values():
        _check_event_links(map_data, events)
        _check_encounter_ids(map_data, game_data)
        _check_event_fights(map_data, events)
        _check_exit_targets(map_data, maps)
    return maps


def load_map(data_dir: Path, map_id: str) -> MapData:
    """Load `maps/<map_id>.json` from `data_dir`, building a new grid on each call.

    Links to other maps, events, and creature data are only checked by `load_maps`.
    """
    base_dir = Path(data_dir)
    terrains = _load_terrains(base_dir)
    filename = f"maps/{map_id}.json"
    raw = _read_json_object(base_dir, filename)

    file_id = _require_str(raw, "id", filename)
    if file_id != map_id:
        raise ValueError(f"Map id '{file_id}' in {filename} does not match the file name.")
    ctx = f"map '{map_id}'"
    name = _require_str(raw, "name", ctx)
    grid = _build_grid(raw, terrains, ctx)

    spawn = _parse_position(raw.get("spawn"), grid, f"{ctx}.spawn")
    npcs = _parse_npcs(raw, grid, ctx)
    triggers = _parse_triggers(raw, grid, ctx)

    exits = _parse_exits(raw, grid, ctx)

    occupied = [("spawn", spawn), *((f"npc '{npc.id}'", npc.position) for npc in npcs)]
    exit_tiles = [(f"exit '{e.id}'", e.position) for e in exits]
    _reject_overlaps([*occupied, *exit_tiles], ctx)
    _reject_overlaps([*((f"trigger '{t.id}'", t.position) for t in triggers), *exit_tiles], ctx)
    encounters = _parse_encounters(raw, grid, npcs, occupied + exit_tiles, ctx)

    return MapData(
        id=map_id,
        name=name,
        grid=grid,
        spawn=spawn,
        npcs=npcs,
        triggers=triggers,
        exits=exits,
        encounters=encounters,
    )


def _read_json_object(data_dir: Path, filename: str) -> dict[str, Any]:
    path = data_dir / filename
    if not path.is_file():
        raise ValueError(f"Missing required data file: {filename} (expected at {path})")

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {filename}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Expected a JSON object in {filename}, got {type(raw).__name__}.")
    return raw


def _require_bool(obj: dict[str, Any], key: str, context: str) -> bool:
    if key not in obj:
        raise ValueError(f"Missing required field '{key}' in {context}.")
    value = obj[key]
    if not isinstance(value, bool):
        raise ValueError(f"Field '{key}' in {context} must be a boolean.")
    return value


def _require_list(obj: dict[str, Any], key: str, context: str) -> list[Any]:
    if key not in obj:
        raise ValueError(f"Missing required field '{key}' in {context}.")
    value = obj[key]
    if not isinstance(value, list):
        raise ValueError(f"Field '{key}' in {context} must be a list.")
    return value


def _load_terrains(data_dir: Path) -> dict[str, dict[str, Any]]:
    """Return terrain id -> `Tile` keyword arguments."""
    terrains: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(_read_json_list(data_dir, "terrains.json")):
        terrain_id = _require_str(item, "id", f"terrains.json[{idx}]")
        if terrain_id in terrains:
            raise ValueError(f"Duplicate terrain id '{terrain_id}' in terrains.json.")
        ctx = f"terrain '{terrain_id}'"
        raw_cover = _require_str(item, "cover", ctx)
        try:
            cover = Cover(raw_cover)
        except ValueError as exc:
            raise ValueError(f"Invalid cover '{raw_cover}' in {ctx}.") from exc
        terrains[terrain_id] = {
            "is_walkable": _require_bool(item, "walkable", ctx),
            "movement_cost": _require_int(item, "movement_cost", ctx, min_value=1),
            "blocks_vision": _require_bool(item, "blocks_vision", ctx),
            "cover": cover,
            "is_stairs": _require_bool(item, "stairs", ctx),
            "terrain": terrain_id,
        }
    return terrains


def _parse_rows(raw: dict[str, Any], key: str, context: str) -> list[str]:
    rows = _require_list(raw, key, context)
    if not rows or not all(isinstance(row, str) and row for row in rows):
        raise ValueError(f"Field '{key}' in {context} must be a non-empty list of row strings.")
    if any(len(row) != len(rows[0]) for row in rows):
        raise ValueError(f"All rows of '{key}' in {context} must have the same length.")
    return rows


def _parse_legend(
    raw: dict[str, Any], terrains: dict[str, dict[str, Any]], context: str
) -> dict[str, dict[str, Any]]:
    legend = raw.get("legend")
    if not isinstance(legend, dict):
        raise ValueError(f"Field 'legend' in {context} must be an object.")
    for symbol, terrain_id in legend.items():
        if len(symbol) != 1:
            raise ValueError(f"Legend symbol '{symbol}' in {context} must be one character.")
        if not isinstance(terrain_id, str) or terrain_id not in terrains:
            raise ValueError(f"Unknown terrain id '{terrain_id}' in {context}.legend.")
    return {symbol: terrains[terrain_id] for symbol, terrain_id in legend.items()}


def _build_grid(
    raw: dict[str, Any], terrains: dict[str, dict[str, Any]], context: str
) -> GridMap:
    legend = _parse_legend(raw, terrains, context)
    tiles = _parse_rows(raw, "tiles", context)
    elevation = _parse_rows(raw, "elevation", context)
    size = (len(tiles[0]), len(tiles))
    elevation_size = (len(elevation[0]), len(elevation))
    if elevation_size != size:
        raise ValueError(
            f"Grid sizes differ in {context}: tiles are {size[0]}x{size[1]}, "
            f"elevation is {elevation_size[0]}x{elevation_size[1]}."
        )

    rows: list[list[Tile]] = []
    for y, (symbols, heights) in enumerate(zip(tiles, elevation)):
        row: list[Tile] = []
        for x, (symbol, height) in enumerate(zip(symbols, heights)):
            if symbol not in legend:
                raise ValueError(f"Unknown legend symbol '{symbol}' at [{x}, {y}] in {context}.")
            if height not in _DIGITS:
                raise ValueError(f"Elevation at [{x}, {y}] in {context} must be a digit.")
            row.append(Tile(**legend[symbol], elevation=int(height)))
        rows.append(row)
    return GridMap(rows)


def _parse_coordinates(raw: Any, context: str) -> Position:
    """Parse an `[x, y]` pair of integers."""
    if (
        not isinstance(raw, list)
        or len(raw) != 2
        or any(isinstance(value, bool) or not isinstance(value, int) for value in raw)
    ):
        raise ValueError(f"Field {context} must be a position [x, y] of two integers.")
    return (raw[0], raw[1])


def _parse_position(raw: Any, grid: GridMap, context: str) -> Position:
    """Parse an `[x, y]` position that must be a walkable tile of `grid`."""
    position = _parse_coordinates(raw, context)
    _require_walkable(position, grid, context)
    return position


def _require_walkable(position: Position, grid: GridMap, context: str) -> None:
    raw = list(position)
    if not grid.in_bounds(position):
        raise ValueError(f"Position {raw} of {context} is outside the map.")
    if not grid.tile(position).is_walkable:
        raise ValueError(f"Position {raw} of {context} is not walkable.")


def _parse_entries(
    raw: dict[str, Any], key: str, kind: str, context: str
) -> list[tuple[str, str, dict[str, Any]]]:
    """Return `(id, context, entry)` for each object in `raw[key]`, with unique ids."""
    entries: list[tuple[str, str, dict[str, Any]]] = []
    seen: set[str] = set()
    for idx, item in enumerate(_require_list(raw, key, context)):
        if not isinstance(item, dict):
            raise ValueError(f"Entry #{idx} of '{key}' in {context} must be a JSON object.")
        entry_id = _require_str(item, "id", f"{context}.{key}[{idx}]")
        if entry_id in seen:
            raise ValueError(f"Duplicate {kind} id '{entry_id}' in {context}.")
        seen.add(entry_id)
        entries.append((entry_id, f"{context}.{kind} '{entry_id}'", item))
    return entries


def _parse_npcs(raw: dict[str, Any], grid: GridMap, context: str) -> tuple[NpcDef, ...]:
    return tuple(
        NpcDef(
            id=npc_id,
            name=_require_str(item, "name", ctx),
            sprite_id=_require_str(item, "sprite_id", ctx),
            position=_parse_position(item.get("position"), grid, f"{ctx}.position"),
            waypoints=tuple(
                _parse_position(waypoint, grid, f"{ctx}.waypoints")
                for waypoint in _require_list(item, "waypoints", ctx)
            ),
            message=_require_str(item, "message", ctx),
            event=_parse_event_ref(item, ctx),
            hide_after_event=_optional_str(item, "hide_after_event", ctx),
            service=_parse_service(item, ctx),
            aggro_radius=_parse_aggro_radius(item, ctx),
            immortal=_require_bool(item, "immortal", ctx) if "immortal" in item else False,
        )
        for npc_id, ctx, item in _parse_entries(raw, "npcs", "npc", context)
    )


def _parse_aggro_radius(item: dict[str, Any], context: str) -> int:
    radius = item.get("aggro_radius", 0)
    if type(radius) is not int or radius < 0:
        raise ValueError(f"'aggro_radius' must be a non-negative integer in {context}.")
    if radius and item.get("event") is None:
        raise ValueError(f"'aggro_radius' needs an 'event' in {context}.")
    return radius


def _optional_str(obj: dict[str, Any], key: str, context: str) -> str | None:
    return None if obj.get(key) is None else _require_str(obj, key, context)


def _parse_event_ref(item: dict[str, Any], context: str) -> EventRef | None:
    raw = item.get("event")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"Field 'event' in {context} must be an object.")
    return EventRef(
        event_id=_require_str(raw, "event_id", f"{context}.event"),
        node_id=_require_str(raw, "node_id", f"{context}.event"),
    )


def _parse_service(item: dict[str, Any], context: str) -> str | None:
    service = _optional_str(item, "service", context)
    if service is not None and service not in SERVICES:
        raise ValueError(f"Unknown service '{service}' in {context}.")
    return service


def _parse_triggers(raw: dict[str, Any], grid: GridMap, context: str) -> tuple[TriggerDef, ...]:
    triggers: list[TriggerDef] = []
    for trigger_id, ctx, item in _parse_entries(raw, "triggers", "trigger", context):
        trigger = TriggerDef(
            id=trigger_id,
            position=_parse_position(item.get("position"), grid, f"{ctx}.position"),
            once=_require_bool(item, "once", ctx),
            message=_optional_str(item, "message", ctx),
            event=_parse_event_ref(item, ctx),
        )
        if trigger.message is None and trigger.event is None:
            raise ValueError(f"{ctx} needs a 'message' or 'event'.")
        triggers.append(trigger)
    return tuple(triggers)


def _parse_exits(raw: dict[str, Any], grid: GridMap, context: str) -> tuple[ExitDef, ...]:
    if "exits" not in raw:
        return ()
    exits: list[ExitDef] = []
    for exit_id, ctx, item in _parse_entries(raw, "exits", "exit", context):
        exit_def = ExitDef(
            id=exit_id,
            position=_parse_position(item.get("position"), grid, f"{ctx}.position"),
            target_map=_require_str(item, "target_map", ctx),
            # Walkability depends on the destination map: see `_check_exit_targets`.
            target_position=_parse_coordinates(
                item.get("target_position"), f"{ctx}.target_position"
            ),
            required_flag=_optional_str(item, "required_flag", ctx),
            required_events=_parse_str_tuple(item, "required_events", ctx),
            locked_message=_optional_str(item, "locked_message", ctx),
        )
        lockable = exit_def.required_flag is not None or exit_def.required_events
        if lockable and exit_def.locked_message is None:
            raise ValueError(f"{ctx} can be locked, so it needs a 'locked_message'.")
        exits.append(exit_def)
    return tuple(exits)


def _parse_encounters(
    raw: dict[str, Any],
    grid: GridMap,
    npcs: tuple[NpcDef, ...],
    taken: list[tuple[str, Position]],
    context: str,
) -> tuple[EncounterDef, ...]:
    """Parse the fixed fights of a map; `taken` are the tiles already in use."""
    if "encounters" not in raw:
        return ()
    npc_ids = {npc.id for npc in npcs}
    encounters: list[EncounterDef] = []
    for encounter_id, ctx, item in _parse_entries(raw, "encounters", "encounter", context):
        members: set[str] = set()
        placed: list[tuple[str, Position]] = []

        def place(entry: Any, label: str) -> tuple[str | None, Position | None]:
            if not isinstance(entry, dict):
                raise ValueError(f"{label} must be a JSON object.")
            if ("npc" in entry) == ("position" in entry):
                raise ValueError(f"{label} needs exactly one of 'npc' or 'position'.")
            if "position" in entry:
                position = _parse_position(entry["position"], grid, f"{label}.position")
                placed.append((label, position))
                return None, position
            npc_id = _require_str(entry, "npc", label)
            if npc_id not in npc_ids:
                raise ValueError(f"Unknown npc '{npc_id}' in {label}.")
            claim(npc_id, label)
            return npc_id, None

        def claim(member_id: str, label: str) -> None:
            if member_id in members:
                raise ValueError(f"'{member_id}' appears twice: {label}.")
            members.add(member_id)

        raw_enemies = _require_list(item, "enemies", ctx)
        if not raw_enemies:
            raise ValueError(f"Field 'enemies' in {ctx} must not be empty.")
        enemies: list[EnemyPlacement] = []
        for idx, entry in enumerate(raw_enemies):
            label = f"{ctx}.enemies[{idx}]"
            npc_id, position = place(entry, label)
            enemy_id = _require_str(entry, "enemy_id", label)
            enemies.append(EnemyPlacement(enemy_id, npc_id, position))

        participants: list[ParticipantDef] = []
        raw_participants = (
            _require_list(item, "participants", ctx) if "participants" in item else []
        )
        for idx, entry in enumerate(raw_participants):
            label = f"{ctx}.participants[{idx}]"
            npc_id, position = place(entry, label)
            creature_id = _require_str(entry, "creature_id", label)
            if npc_id is None:
                claim(creature_id, label)
            raw_behavior = _require_str(entry, "behavior", label)
            try:
                behavior = Behavior(raw_behavior)
            except ValueError as exc:
                raise ValueError(f"Unknown behavior '{raw_behavior}' in {label}.") from exc
            flag = _optional_str(entry, "required_flag", label)
            if (behavior is Behavior.HELPER) != (flag is not None):
                raise ValueError(f"Only a helper takes, and must have, 'required_flag': {label}.")
            participants.append(
                ParticipantDef(
                    npc_id or creature_id, creature_id, behavior, npc_id, position, flag
                )
            )

        _reject_overlaps([*taken, *placed], ctx)
        encounters.append(EncounterDef(encounter_id, tuple(enemies), tuple(participants)))
    return tuple(encounters)


def _check_encounter_ids(map_data: MapData, game_data: GameData | None) -> None:
    names = game_data.encounters if game_data else {}
    enemies = game_data.enemies if game_data else {}
    allies = game_data.allies if game_data else {}
    for encounter in map_data.encounters:
        ctx = f"map '{map_data.id}'.encounter '{encounter.id}'"
        if encounter.id not in names:
            raise ValueError(f"Unknown encounter '{encounter.id}' in {ctx}.")
        for enemy in encounter.enemies:
            if enemy.enemy_id not in enemies:
                raise ValueError(f"Unknown enemy id '{enemy.enemy_id}' in {ctx}.")
        surrender = names[encounter.id].surrender_enemy_id
        if surrender is not None and surrender not in {e.enemy_id for e in encounter.enemies}:
            raise ValueError(f"The surrender enemy '{surrender}' is not fighting in {ctx}.")
        for participant in encounter.participants:
            if participant.creature_id not in allies:
                raise ValueError(f"Unknown creature id '{participant.creature_id}' in {ctx}.")


def _check_event_fights(map_data: MapData, events: Mapping[str, NarrativeEvent]) -> None:
    """Every fight an event started on this map can lead to needs an encounter here."""
    declared = {encounter.id for encounter in map_data.encounters}
    refs = [s.event for s in (*map_data.npcs, *map_data.triggers) if s.event]
    for event_id in {ref.event_id for ref in refs}:
        for node in events[event_id].nodes.values():
            for choice in node.choices:
                outcomes = [choice.outcome]
                if choice.check is not None:
                    check = choice.check
                    outcomes += [
                        check.success,
                        check.failure,
                        check.critical_success,
                        check.critical_failure,
                    ]
                for outcome in outcomes:
                    fight = outcome.trigger_combat_pool_id if outcome else None
                    if fight is not None and fight not in declared:
                        raise ValueError(
                            f"Map '{map_data.id}' has no encounter '{fight}' "
                            f"for event '{event_id}'."
                        )


def _check_event_links(map_data: MapData, events: Mapping[str, NarrativeEvent]) -> None:
    def require_event(event_id: str, context: str) -> NarrativeEvent:
        if event_id not in events:
            raise ValueError(f"Unknown event '{event_id}' in {context}.")
        return events[event_id]

    ctx = f"map '{map_data.id}'"
    sources = [
        *((f"{ctx}.npc '{npc.id}'", npc.event) for npc in map_data.npcs),
        *((f"{ctx}.trigger '{t.id}'", t.event) for t in map_data.triggers),
    ]
    for source, ref in sources:
        if ref is not None and ref.node_id not in require_event(ref.event_id, source).nodes:
            raise ValueError(f"Unknown node '{ref.node_id}' of '{ref.event_id}' in {source}.")
    for npc in map_data.npcs:
        if npc.hide_after_event is not None:
            require_event(npc.hide_after_event, f"{ctx}.npc '{npc.id}'")
    for exit_def in map_data.exits:
        for event_id in exit_def.required_events:
            require_event(event_id, f"{ctx}.exit '{exit_def.id}'")


def _check_exit_targets(map_data: MapData, maps: Mapping[str, MapData]) -> None:
    for exit_def in map_data.exits:
        ctx = f"map '{map_data.id}'.exit '{exit_def.id}'"
        target = maps.get(exit_def.target_map)
        if target is None:
            raise ValueError(f"Unknown target map '{exit_def.target_map}' in {ctx}.")
        arrival = exit_def.target_position
        _require_walkable(arrival, target.grid, f"{ctx}.target_position")
        if any(npc.position == arrival for npc in target.npcs):
            raise ValueError(f"Arrival {list(arrival)} of {ctx} is where an NPC stands.")


def _reject_overlaps(placed: list[tuple[str, Position]], context: str) -> None:
    taken: dict[Position, str] = {}
    for label, position in placed:
        if position in taken:
            raise ValueError(f"In {context}, {label} and {taken[position]} overlap at {position}.")
        taken[position] = label
