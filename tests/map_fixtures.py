"""Loader for maps that exist only for tests, using the shipped terrain table."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from fenrigaard.core.maps import MapData
from fenrigaard.data_loader.map_loader import load_map

_TESTS_DIR = Path(__file__).resolve().parent
_TERRAINS = _TESTS_DIR.parent / "data" / "terrains.json"


def load_fixture_map(map_id: str) -> MapData:
    """Load `tests/fixtures/maps/<map_id>.json`, building a new grid on each call."""
    with tempfile.TemporaryDirectory() as temp:
        data_dir = Path(temp)
        (data_dir / "maps").mkdir()
        shutil.copy(_TERRAINS, data_dir / "terrains.json")
        shutil.copy(_TESTS_DIR / "fixtures" / "maps" / f"{map_id}.json", data_dir / "maps")
        return load_map(data_dir, map_id)
