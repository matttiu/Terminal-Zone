"""Locations and zone maps.

A map is a graph of nodes loaded from a single JSON file. Nodes carry a handful
of properties the engine gives mechanical meaning (shelter, restricted,
radiation, anomaly risk, resources) plus free-form ``tags`` that content and AI
use to find each other — "go somewhere tagged hotspot" rather than "go to the
Factory".
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Mapping

from ..content import schema as s
from ..errors import ContentError

LOCATION_KEYS = (
    "id", "name", "description", "owner", "shelter", "restricted",
    "radiation", "anomaly_risk", "resources", "loot_table", "tags",
    "links", "transition", "entities", "pos", "map_label", "art",
    "cover", "artifact_table", "artifact_cap", "truce", "stash",
)
MAP_KEYS = ("id", "name", "description", "population", "ambient_spawns", "locations", "underground")


@dataclass(frozen=True)
class Transition:
    """A link from this node into another map.

    When ``two_way`` is set and the destination node declares no crossing of its
    own, the loader adds the return trip. That is what lets a mod bolt a new map
    onto the existing world by declaring one gateway, without editing — or even
    shipping a copy of — the map it attaches to.
    """

    map_id: str
    entry: str | None = None
    two_way: bool = True


@dataclass(frozen=True)
class SpawnDirective:
    """A named entity placed on a node when the map is first populated.

    ``respawn_turns`` lets a setpiece come back after it is killed, so a trader
    the Zone swallows is eventually replaced rather than lost for the run. Zero
    means gone for good.
    """

    template: str
    count: tuple[int, int] = (1, 1)
    respawn_turns: int = 0

    @property
    def minimum(self) -> int:
        return max(1, self.count[0])


class Location:
    """One node in a :class:`ZoneMap`.

    Content-defined fields are read-only in spirit; ``resources``, ``corpses``
    and ``ground_items`` are the mutable runtime state.
    """

    __slots__ = (
        "id", "name", "description", "map_id", "owner", "shelter", "restricted",
        "radiation", "anomaly_risk", "loot_table", "tags", "transition",
        "spawns", "neighbors", "max_resources", "resources", "corpses",
        "ground_items", "pos", "map_label", "art",
        "cover", "artifact_table", "artifact_cap", "artifacts", "underground", "truce", "stash",
    )

    def __init__(
        self,
        location_id: str,
        name: str,
        map_id: str,
        description: str = "",
        owner: str | None = None,
        shelter: bool = False,
        restricted: bool = False,
        radiation: float = 0.0,
        anomaly_risk: float = 0.0,
        resources: int = 0,
        loot_table: str | None = None,
        tags: Iterable[str] = (),
        transition: Transition | None = None,
        spawns: Iterable[SpawnDirective] = (),
        pos: tuple[float, float] | None = None,
        map_label: str | None = None,
        art: Iterable[str] = (),
        cover: float = 0.0,
        artifact_table: str | None = None,
        artifact_cap: int = 0,
        truce: bool = False,
        stash: bool = False,
    ) -> None:
        self.id = location_id
        self.name = name
        self.map_id = map_id
        self.description = description
        self.owner = owner
        self.shelter = shelter
        self.restricted = restricted
        self.radiation = radiation
        self.anomaly_risk = anomaly_risk
        self.loot_table = loot_table
        self.tags = frozenset(tags)
        self.transition = transition
        self.spawns = tuple(spawns)
        # Presentation only: where the node sits on the drawn map, the shorter
        # name to print there, and optional ASCII art for the location panel.
        self.pos = pos
        self.map_label = map_label or name
        self.art = tuple(art)
        # How much a defender who takes cover here is protected (0 = use the
        # balance default). Artifacts grow hidden in the node, up to the cap.
        self.cover = cover
        self.artifact_table = artifact_table
        self.artifact_cap = artifact_cap
        self.artifacts: list = []
        # Neutral ground: nobody starts a fight here, the player included.
        self.truce = truce
        # The player can leave things here and find them again (store/retrieve).
        self.stash = stash
        # Set from the map: nothing on the surface (storms) reaches down here.
        self.underground = False

        self.neighbors: dict[str, "Location"] = {}
        self.max_resources = max(0, int(resources))
        self.resources = self.max_resources
        self.corpses: list = []
        self.ground_items: list = []

    # --- graph ---
    def link(self, other: "Location", bidirectional: bool = True) -> None:
        self.neighbors[other.id] = other
        if bidirectional:
            other.neighbors[self.id] = self

    def neighbor_list(self) -> list["Location"]:
        return list(self.neighbors.values())

    # --- queries ---
    def has_tag(self, tag: str) -> bool:
        return tag.lower() in self.tags

    def has_any_tag(self, tags: Iterable[str]) -> bool:
        return any(tag.lower() in self.tags for tag in tags)

    @property
    def storm_proof(self) -> bool:
        """Whether a storm can reach someone standing here."""
        return self.shelter or self.underground

    @property
    def is_gateway(self) -> bool:
        return self.transition is not None

    @property
    def has_resources(self) -> bool:
        return self.resources > 0

    def take_resource(self) -> bool:
        """Consume one unit from the node's pool. False when picked clean."""
        if self.resources <= 0:
            return False
        self.resources -= 1
        return True

    def replenish(self, amount: int = 1, cap: int | None = None) -> None:
        ceiling = self.max_resources if cap is None else max(self.max_resources, cap)
        self.resources = min(ceiling, self.resources + amount)

    def __repr__(self) -> str:
        return f"<Location {self.map_id}:{self.id}>"


class ZoneMap:
    """A graph of locations, with BFS helpers the AI and UI both use."""

    def __init__(self, map_id: str, name: str, description: str = "") -> None:
        self.id = map_id
        self.name = name
        self.description = description
        self.locations: dict[str, Location] = {}
        self.quotas: dict[str, int] = {}
        self.spawn_tags: tuple[str, ...] = ()
        self.ambient_spawns: tuple["AmbientSpawn", ...] = ()
        self.underground = False

    # --- structure ---
    def add(self, location: Location) -> None:
        if location.id in self.locations:
            raise ContentError(f"duplicate location id '{location.id}'", f"maps/{self.id}")
        self.locations[location.id] = location

    def get(self, location_id: str | None) -> Location | None:
        if not location_id:
            return None
        return self.locations.get(location_id.lower())

    def require(self, location_id: str, path: str) -> Location:
        location = self.get(location_id)
        if location is None:
            raise ContentError(
                f"unknown location '{location_id}' in map '{self.id}'; known ids: "
                + ", ".join(sorted(self.locations)),
                path,
            )
        return location

    def __iter__(self) -> Iterator[Location]:
        return iter(self.locations.values())

    def __len__(self) -> int:
        return len(self.locations)

    # --- queries ---
    def with_tag(self, tag: str) -> list[Location]:
        return [loc for loc in self.locations.values() if loc.has_tag(tag)]

    def with_any_tag(self, tags: Iterable[str]) -> list[Location]:
        wanted = {tag.lower() for tag in tags}
        if not wanted:
            return []
        return [loc for loc in self.locations.values() if loc.tags & wanted]

    def owned_by(self, faction_id: str) -> list[Location]:
        return [loc for loc in self.locations.values() if loc.owner == faction_id]

    def gateways(self) -> list[Location]:
        return [loc for loc in self.locations.values() if loc.is_gateway]

    def shelters(self) -> list[Location]:
        return [loc for loc in self.locations.values() if loc.shelter]

    # --- pathfinding ---
    def path(self, start_id: str, goal_id: str) -> list[str] | None:
        """Shortest node-id path from start to goal, inclusive. None if unreachable."""
        if start_id == goal_id:
            return [start_id]
        if start_id not in self.locations or goal_id not in self.locations:
            return None
        previous: dict[str, str | None] = {start_id: None}
        queue = deque([start_id])
        while queue:
            current = queue.popleft()
            for neighbor_id in self.locations[current].neighbors:
                if neighbor_id in previous:
                    continue
                previous[neighbor_id] = current
                if neighbor_id == goal_id:
                    chain = [neighbor_id]
                    while previous[chain[-1]] is not None:
                        chain.append(previous[chain[-1]])
                    return list(reversed(chain))
                queue.append(neighbor_id)
        return None

    def next_step(self, start_id: str, goal_id: str) -> Location | None:
        """The single node to move to when heading from start toward goal."""
        route = self.path(start_id, goal_id)
        if not route or len(route) < 2:
            return None
        return self.get(route[1])

    def distance(self, start_id: str, goal_id: str) -> int | None:
        route = self.path(start_id, goal_id)
        return None if route is None else len(route) - 1

    def distances_from(self, start_id: str, limit: int) -> dict[str, int]:
        """BFS depths up to ``limit``, used by the local map display."""
        if start_id not in self.locations:
            return {}
        depths = {start_id: 0}
        queue = deque([start_id])
        while queue:
            current = queue.popleft()
            if depths[current] >= limit:
                continue
            for neighbor_id in self.locations[current].neighbors:
                if neighbor_id not in depths:
                    depths[neighbor_id] = depths[current] + 1
                    queue.append(neighbor_id)
        return depths

    def nearest(self, start_id: str, candidates: Iterable[Location]) -> Location | None:
        """The closest reachable candidate, or None."""
        best: Location | None = None
        best_distance: int | None = None
        for candidate in candidates:
            if candidate.id == start_id:
                return candidate
            hops = self.distance(start_id, candidate.id)
            if hops is None:
                continue
            if best_distance is None or hops < best_distance:
                best, best_distance = candidate, hops
        return best

    def __repr__(self) -> str:
        return f"<ZoneMap {self.id} ({len(self.locations)} nodes)>"


@dataclass(frozen=True)
class AmbientSpawn:
    """A recurring wildlife/occupancy rule applied to every node with the tags."""

    tags: tuple[str, ...]
    templates: tuple[tuple[str, float], ...]
    chance: float
    count: tuple[int, int]
    max_per_node: int


def _parse_pos(entry: Mapping, where: str) -> tuple[float, float] | None:
    """An optional ``[x, y]`` grid position for the drawn map."""
    if "pos" not in entry:
        return None
    value = s.array(entry["pos"], s.sub(where, "pos"))
    if len(value) != 2 or not all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in value
    ):
        raise ContentError("expected [x, y] with two numbers", s.sub(where, "pos"))
    return float(value[0]), float(value[1])


def _parse_art(entry: Mapping, where: str) -> tuple[str, ...]:
    """ASCII art as an array of lines, or one string with newlines."""
    value = entry.get("art")
    if value is None:
        return ()
    if isinstance(value, str):
        return tuple(value.splitlines())
    lines = s.array(value, s.sub(where, "art"))
    for index, line in enumerate(lines):
        if not isinstance(line, str):
            raise ContentError("expected a string", s.sub(s.sub(where, "art"), index))
    return tuple(lines)


def parse_map(raw: Mapping, path: str) -> ZoneMap:
    """Build a :class:`ZoneMap` from one map JSON file.

    Links are declared once per pair; the loader makes them bidirectional and
    verifies every referenced node exists, so a typo fails at load rather than
    stranding an NPC ten minutes into a session.
    """
    map_id = s.get_id(raw, "id", path)
    zone = ZoneMap(
        map_id=map_id,
        name=s.get_str(raw, "name", path, map_id.title()),
        description=s.get_str(raw, "description", path, ""),
    )

    entries = s.get_list(raw, "locations", path)
    if not entries:
        raise ContentError("a map needs at least one location", s.sub(path, "locations"))

    pending_links: list[tuple[str, list[str], str]] = []
    for index, entry in enumerate(entries):
        entry_path = s.sub(s.sub(path, "locations"), index)
        entry = s.obj(entry, entry_path)
        location_id = s.get_id(entry, "id", entry_path)
        where = f"{path}.locations[{location_id}]"

        transition = None
        if "transition" in entry:
            block = s.get_dict(entry, "transition", where)
            transition_path = s.sub(where, "transition")
            transition = Transition(
                map_id=s.get_id(block, "map", transition_path),
                entry=s.get_id(block, "entry", transition_path, None),
                two_way=s.get_bool(block, "two_way", transition_path, True),
            )

        spawns: list[SpawnDirective] = []
        for spawn_index, spawn in enumerate(s.get_list(entry, "entities", where)):
            spawn_path = s.sub(s.sub(where, "entities"), spawn_index)
            spawn = s.obj(spawn, spawn_path)
            spawns.append(
                SpawnDirective(
                    template=s.get_id(spawn, "template", spawn_path),
                    count=s.get_range(spawn, "count", spawn_path, (1, 1)),
                    respawn_turns=s.get_int(spawn, "respawn_turns", spawn_path, 0),
                )
            )

        location = Location(
            location_id=location_id,
            name=s.get_str(entry, "name", where, location_id.replace("_", " ").title()),
            map_id=map_id,
            description=s.get_str(entry, "description", where, ""),
            owner=s.get_id(entry, "owner", where, None),
            shelter=s.get_bool(entry, "shelter", where, False),
            restricted=s.get_bool(entry, "restricted", where, False),
            radiation=s.get_number(entry, "radiation", where, 0.0),
            anomaly_risk=s.get_number(entry, "anomaly_risk", where, 0.0),
            resources=s.get_int(entry, "resources", where, 0),
            loot_table=s.get_id(entry, "loot_table", where, None),
            tags=s.get_id_list(entry, "tags", where),
            transition=transition,
            spawns=spawns,
            pos=_parse_pos(entry, where),
            map_label=s.get_str(entry, "map_label", where, None),
            art=_parse_art(entry, where),
            cover=s.get_number(entry, "cover", where, 0.0),
            artifact_table=s.get_id(entry, "artifact_table", where, None),
            artifact_cap=s.get_int(entry, "artifact_cap", where, 0),
            truce=s.get_bool(entry, "truce", where, False),
            stash=s.get_bool(entry, "stash", where, False),
        )
        zone.add(location)

        unexpected = s.unknown_keys(entry, LOCATION_KEYS, where)
        if unexpected:
            raise ContentError(
                "unrecognised field(s): " + ", ".join(unexpected)
                + f"; supported fields are: {', '.join(LOCATION_KEYS)}",
                where,
            )
        pending_links.append((location_id, s.get_id_list(entry, "links", where), where))

    for location_id, links, where in pending_links:
        source = zone.locations[location_id]
        for link_index, target_id in enumerate(links):
            if target_id == location_id:
                raise ContentError("a location cannot link to itself", s.sub(s.sub(where, "links"), link_index))
            target = zone.require(target_id, s.sub(s.sub(where, "links"), link_index))
            source.link(target)

    population = s.get_dict(raw, "population", path)
    population_path = s.sub(path, "population")
    quotas = s.get_dict(population, "quotas", population_path)
    for template_id, count in quotas.items():
        if isinstance(count, bool) or not isinstance(count, (int, float)) or count < 0:
            raise ContentError(
                "quota must be a non-negative whole number",
                s.sub(s.sub(population_path, "quotas"), template_id),
            )
        zone.quotas[str(template_id).lower()] = int(count)
    zone.spawn_tags = tuple(s.get_id_list(population, "spawn_tags", population_path))

    ambient: list[AmbientSpawn] = []
    for index, entry in enumerate(s.get_list(raw, "ambient_spawns", path)):
        entry_path = s.sub(s.sub(path, "ambient_spawns"), index)
        entry = s.obj(entry, entry_path)
        templates: list[tuple[str, float]] = []
        for template_index, template in enumerate(s.get_list(entry, "templates", entry_path)):
            template_path = s.sub(s.sub(entry_path, "templates"), template_index)
            if isinstance(template, str):
                templates.append((template.lower(), 1.0))
                continue
            template = s.obj(template, template_path)
            templates.append(
                (
                    s.get_id(template, "template", template_path),
                    s.get_number(template, "weight", template_path, 1.0),
                )
            )
        if not templates:
            raise ContentError("ambient spawn lists no templates", entry_path)
        ambient.append(
            AmbientSpawn(
                tags=tuple(s.get_id_list(entry, "tags", entry_path)),
                templates=tuple(templates),
                chance=s.get_number(entry, "chance", entry_path, 0.1),
                count=s.get_range(entry, "count", entry_path, (1, 1)),
                max_per_node=s.get_int(entry, "max_per_node", entry_path, 3),
            )
        )
    zone.ambient_spawns = tuple(ambient)
    zone.underground = s.get_bool(raw, "underground", path, False)
    for location in zone:
        location.underground = zone.underground

    unexpected = s.unknown_keys(raw, MAP_KEYS, path)
    if unexpected:
        raise ContentError(
            "unrecognised field(s): " + ", ".join(unexpected)
            + f"; supported fields are: {', '.join(MAP_KEYS)}",
            path,
        )
    return zone
