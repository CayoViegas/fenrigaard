"""Map and terrain JSON loader with validation.

This is the only module that knows the map file format.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fenrigaard.core.grid import Cover, GridMap, Position, Tile
from fenrigaard.core.maps import MapData, NpcDef, TriggerDef
from fenrigaard.data_loader.loader import _read_json_list, _require_int, _require_str

_DIGITS = "0123456789"


def load_map(data_dir: Path, map_id: str) -> MapData:
    """Load `maps/<map_id>.json` from `data_dir`, building a new grid on each call."""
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

    _reject_overlaps(
        [("spawn", spawn), *((f"npc '{npc.id}'", npc.position) for npc in npcs)], ctx
    )
    _reject_overlaps([(f"trigger '{t.id}'", t.position) for t in triggers], ctx)

    return MapData(id=map_id, name=name, grid=grid, spawn=spawn, npcs=npcs, triggers=triggers)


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


def _parse_position(raw: Any, grid: GridMap, context: str) -> Position:
    """Parse an `[x, y]` position that must be a walkable tile of `grid`."""
    if (
        not isinstance(raw, list)
        or len(raw) != 2
        or any(isinstance(value, bool) or not isinstance(value, int) for value in raw)
    ):
        raise ValueError(f"Field {context} must be a position [x, y] of two integers.")
    position = (raw[0], raw[1])
    if not grid.in_bounds(position):
        raise ValueError(f"Position {raw} of {context} is outside the map.")
    if not grid.tile(position).is_walkable:
        raise ValueError(f"Position {raw} of {context} is not walkable.")
    return position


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
        )
        for npc_id, ctx, item in _parse_entries(raw, "npcs", "npc", context)
    )


def _parse_triggers(raw: dict[str, Any], grid: GridMap, context: str) -> tuple[TriggerDef, ...]:
    return tuple(
        TriggerDef(
            id=trigger_id,
            position=_parse_position(item.get("position"), grid, f"{ctx}.position"),
            message=_require_str(item, "message", ctx),
            once=_require_bool(item, "once", ctx),
        )
        for trigger_id, ctx, item in _parse_entries(raw, "triggers", "trigger", context)
    )


def _reject_overlaps(placed: list[tuple[str, Position]], context: str) -> None:
    taken: dict[Position, str] = {}
    for label, position in placed:
        if position in taken:
            raise ValueError(f"In {context}, {label} and {taken[position]} overlap at {position}.")
        taken[position] = label
