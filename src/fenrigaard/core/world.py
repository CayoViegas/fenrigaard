"""Pure-Python campaign-long world: the current map, travel, and what has happened."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import replace

from fenrigaard.core.exploration import ExplorationState, MessageRequest
from fenrigaard.core.maps import MapData


class WorldState:
    """One `ExplorationState` per visited map, sharing the set of resolved events.

    `maps` are templates and are never modified. Cross-map references are expected to
    be validated already (see `data_loader.map_loader.load_maps`).
    """

    def __init__(self, maps: Mapping[str, MapData], start_map_id: str) -> None:
        if start_map_id not in maps:
            raise ValueError(f"Unknown start map '{start_map_id}'.")
        self._maps = dict(maps)
        self._start_map_id = start_map_id
        self._fallen_npcs: set[str] = set()  # The dead stay dead across journeys.
        self.reset_journey()

    @property
    def current_map(self) -> MapData:
        """The authored data of the current map; live positions are in `current`."""
        return self._maps[self.current_map_id]

    @property
    def current(self) -> ExplorationState:
        return self._states[self.current_map_id]

    @property
    def resolved_events(self) -> frozenset[str]:
        return frozenset(self._resolved_events)

    def resolve_event(self, event_id: str) -> None:
        """Record a finished event so it never starts again during this journey."""
        self._resolved_events.add(event_id)
        # Other maps drop their hidden NPCs when the leader arrives.
        self.current.remove_hidden_npcs()

    def use_exit(self, exit_id: str, story_flags: set[str]) -> MessageRequest | None:
        """Travel through the exit under the leader.

        Returns None after travelling, or the locked message when the way is closed.
        """
        exit_def = next((e for e in self.current_map.exits if e.id == exit_id), None)
        if exit_def is None or exit_def.position != self.current.leader_position:
            raise ValueError(f"The leader is not on exit '{exit_id}'.")

        flag_missing = (
            exit_def.required_flag is not None and exit_def.required_flag not in story_flags
        )
        if flag_missing or not self._resolved_events.issuperset(exit_def.required_events):
            return MessageRequest(speaker=None, text=exit_def.locked_message, source_id=exit_id)

        self.current.leave()
        self.current_map_id = exit_def.target_map
        if self.current_map_id in self._states:
            self.current.remove_hidden_npcs()
            self.current.enter(exit_def.target_position)
        else:
            self._visit(self.current_map_id, exit_def.target_position)
        return None

    def teleport(self, map_id: str) -> None:
        """Visit a fresh copy of a side map, such as the practice yard, until returning."""
        if map_id not in self._maps or map_id == self.current_map_id:
            raise ValueError(f"Cannot teleport to '{map_id}'.")
        if self._return_map_id is not None:
            raise ValueError("The party is already away.")
        self._return_map_id = self.current_map_id
        self.current_map_id = map_id
        self._visit(map_id, self.current_map.spawn)

    def return_from_teleport(self) -> None:
        """Go back to the map and tile the party teleported from."""
        if self._return_map_id is None:
            raise ValueError("The party has not teleported anywhere.")
        del self._states[self.current_map_id]
        self.current_map_id, self._return_map_id = self._return_map_id, None

    def reset_journey(self) -> None:
        """Forget resolved events and every map, and return to the start map's spawn.

        Party HP and story flags live in `CampaignState` and are not touched.
        """
        self._resolved_events: set[str] = set()
        self._states: dict[str, ExplorationState] = {}
        self.current_map_id = self._start_map_id
        self._return_map_id: str | None = None
        self._visit(self._start_map_id, self.current_map.spawn)

    def _visit(self, map_id: str, position: tuple[int, int]) -> None:
        """Create the state of a map seen for the first time, with the leader on `position`."""
        template = self._maps[map_id]
        map_data = replace(template, grid=copy.deepcopy(template.grid), spawn=position)
        self._states[map_id] = ExplorationState(
            map_data, self._resolved_events, self._fallen_npcs
        )
