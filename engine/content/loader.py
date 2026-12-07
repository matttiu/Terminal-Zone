"""Loading content packs from disk.

A pack is a directory with a ``manifest.json`` that names its data files. Packs
may declare ``requires`` to build on another pack; later packs override earlier
ones by id, which is how a mod replaces a single item or adds a single map
without copying the whole of core.

Loading is strict on purpose: every id a pack mentions is resolved here, so a
typo surfaces as one readable error at startup rather than as a silent gap
halfway through a session.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable, Mapping

from ..errors import ContentError
from ..model.balance import parse_balance
from ..model.comms import parse_comms
from ..model.dialogue import parse_dialogue
from ..model.factions import parse_factions
from ..model.items import parse_item
from ..model.jobs import parse_jobs
from ..model.loot import parse_loot
from ..model.roles import parse_roles
from ..model.templates import LoadoutEntry, parse_name_generators, parse_templates
from ..model.world import parse_map
from ..paths import CONTENT_ROOT
from . import schema as s
from .registry import Content, StartConfig

MANIFEST = "manifest.json"
SECTIONS = ("balance", "factions", "items", "loot", "entities", "dialogue", "maps", "jobs", "comms")


def _read_json(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContentError(f"cannot read file: {exc}", str(path)) from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ContentError(
            f"invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}", str(path)
        ) from exc


def _deep_merge(base: dict, overlay: Mapping) -> dict:
    """Merge overlay into base, recursing into nested objects."""
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = _deep_merge(dict(base[key]), value)
        else:
            base[key] = value
    return base


def _merge_by_id(base: list, overlay: Iterable, path: str) -> list:
    """Merge two arrays of objects keyed by ``id``; overlay entries win."""
    order: list[str] = []
    merged: dict[str, dict] = {}
    for entry in list(base) + list(overlay):
        entry = s.obj(entry, path)
        entry_id = str(entry.get("id", "")).lower()
        if not entry_id:
            raise ContentError("entry is missing an 'id'", path)
        if entry_id not in merged:
            order.append(entry_id)
        merged[entry_id] = entry
    return [merged[entry_id] for entry_id in order]


class _RawPack:
    """The merged JSON of one or more packs, before parsing."""

    def __init__(self) -> None:
        self.balance: dict = {}
        self.factions: dict = {}
        self.items: list = []
        self.loot: dict = {}
        self.entities: dict = {}
        self.dialogue: dict = {}
        self.maps: dict[str, tuple[dict, str]] = {}
        self.jobs: list = []
        self.comms: dict = {}
        self.start: dict = {}
        self.pack_ids: list[str] = []
        # The name and description of the pack the player asked for (the last
        # one absorbed, since dependencies load first).
        self.name = ""
        self.description = ""


def _resolve_files(pack_dir: Path, patterns: Iterable[str], section: str) -> list[Path]:
    """Expand the manifest's file patterns, keeping a stable order."""
    found: list[Path] = []
    for pattern in patterns:
        matches = sorted(pack_dir.glob(pattern))
        if not matches:
            candidate = pack_dir / pattern
            if candidate.is_file():
                matches = [candidate]
        if not matches and "*" not in pattern:
            raise ContentError(
                f"manifest lists '{pattern}' for section '{section}' but the file is missing",
                str(pack_dir / MANIFEST),
            )
        found.extend(matches)
    return found


# The packs that ship with the game, searched after the pack's own folder.
SHIPPED_PACKS = CONTENT_ROOT


def _absorb_pack(pack_dir: Path, raw: _RawPack, seen: set[str], root: Path) -> None:
    """Load one pack (and its dependencies first) into the merged raw data."""
    manifest_path = pack_dir / MANIFEST
    if not manifest_path.is_file():
        raise ContentError(
            f"no {MANIFEST} found; a content pack is a directory containing one",
            str(pack_dir),
        )
    manifest = s.obj(_read_json(manifest_path), str(manifest_path))
    pack_id = s.get_id(manifest, "id", str(manifest_path))

    if pack_id in seen:
        return
    seen.add(pack_id)

    api = s.get_int(manifest, "engine_api", str(manifest_path), 1)
    from .. import ENGINE_API

    if api != ENGINE_API:
        raise ContentError(
            f"pack targets engine API {api} but this engine speaks API {ENGINE_API}",
            str(manifest_path),
        )

    for dependency in s.get_id_list(manifest, "requires", str(manifest_path)):
        dependency_dir = root / dependency
        if not dependency_dir.is_dir():
            # A mod kept outside the game folder can still build on the packs
            # that ship with the game.
            dependency_dir = SHIPPED_PACKS / dependency
        if not dependency_dir.is_dir():
            raise ContentError(
                f"pack requires '{dependency}', which was not found in {root} or {SHIPPED_PACKS}",
                str(manifest_path),
            )
        _absorb_pack(dependency_dir, raw, seen, root)

    files = s.get_dict(manifest, "files", str(manifest_path))
    for section in SECTIONS:
        patterns = s.get_list(files, section, s.sub(str(manifest_path), "files"))
        for file_path in _resolve_files(pack_dir, patterns, section):
            document = _read_json(file_path)
            where = str(file_path.relative_to(root.parent) if root.parent in file_path.parents else file_path)

            if section == "maps":
                document = s.obj(document, where)
                map_id = s.get_id(document, "id", where)
                raw.maps[map_id] = (document, where)
            elif section == "items":
                document = s.obj(document, where)
                raw.items = _merge_by_id(raw.items, s.get_list(document, "items", where), where)
            elif section == "jobs":
                document = s.obj(document, where)
                raw.jobs = _merge_by_id(raw.jobs, s.get_list(document, "jobs", where), where)
            elif section == "entities":
                document = s.obj(document, where)
                templates = _merge_by_id(
                    raw.entities.get("templates", []), s.get_list(document, "templates", where), where
                )
                raw.entities = _deep_merge(raw.entities, document)
                raw.entities["templates"] = templates
            elif section == "factions":
                document = s.obj(document, where)
                factions = _merge_by_id(
                    raw.factions.get("factions", []), s.get_list(document, "factions", where), where
                )
                raw.factions = _deep_merge(raw.factions, document)
                raw.factions["factions"] = factions
            else:
                target = getattr(raw, section)
                setattr(raw, section, _deep_merge(dict(target), s.obj(document, where)))

    if "start" in manifest:
        raw.start = _deep_merge(dict(raw.start), s.get_dict(manifest, "start", str(manifest_path)))
    raw.pack_ids.append(pack_id)
    raw.name = s.get_str(manifest, "name", str(manifest_path), pack_id)
    raw.description = s.get_str(manifest, "description", str(manifest_path), "")


def _parse_start(raw: Mapping, content_path: str) -> StartConfig:
    if not raw:
        raise ContentError(
            "no 'start' block; a playable pack must say where the game begins",
            content_path,
        )
    path = s.sub(content_path, "start")
    loadout = tuple(
        LoadoutEntry(
            item=entry.lower() if isinstance(entry, str) else s.get_id(
                s.obj(entry, s.sub(s.sub(path, "loadout"), index)), "item",
                s.sub(s.sub(path, "loadout"), index),
            ),
            count=(1, 1) if isinstance(entry, str) else s.get_range(
                s.obj(entry, s.sub(s.sub(path, "loadout"), index)), "count",
                s.sub(s.sub(path, "loadout"), index), (1, 1),
            ),
            chance=1.0 if isinstance(entry, str) else s.get_number(
                s.obj(entry, s.sub(s.sub(path, "loadout"), index)), "chance",
                s.sub(s.sub(path, "loadout"), index), 1.0,
            ),
        )
        for index, entry in enumerate(s.get_list(raw, "loadout", path))
    )
    return StartConfig(
        name=s.get_str(raw, "name", path, "You"),
        faction=s.get_id(raw, "faction", path),
        map_id=s.get_id(raw, "map", path),
        location_id=s.get_id(raw, "location", path),
        health=s.get_int(raw, "health", path, 100),
        money=s.get_int(raw, "money", path, 0),
        carry_capacity=s.get_number(raw, "carry_capacity", path, 30.0),
        loadout=loadout,
    )


def _link_reciprocal_transitions(maps: Mapping[str, "ZoneMap"]) -> None:
    """Give every two-way gateway its return trip.

    A mod that adds a map only has to declare the crossing from its own side;
    the node it attaches to gains the way back automatically, provided that node
    is not already a border to somewhere else.
    """
    from ..model.world import Transition

    for zone in maps.values():
        for location in list(zone):
            transition = location.transition
            if transition is None or not transition.two_way or not transition.entry:
                continue
            destination = maps.get(transition.map_id)
            if destination is None:
                continue
            far_side = destination.get(transition.entry)
            if far_side is None or far_side.transition is not None:
                continue
            far_side.transition = Transition(
                map_id=zone.id, entry=location.id, two_way=False
            )


def _cross_validate(content: Content) -> list[str]:
    """Resolve every id one section borrows from another. Raises on failure."""
    warnings: list[str] = []
    factions = content.factions

    for table_id in content.loot.ids():
        table = content.loot.require(table_id, content.source)
        for entry in table.entries:
            if entry.item not in content.items:
                raise ContentError(
                    f"loot table '{table_id}' yields unknown item '{entry.item}'",
                    f"{content.source}/loot.json",
                )

    for template in content.templates.values():
        where = f"{content.source}/entities.json.templates[{template.id}]"
        factions.require(template.faction, where)
        if template.role not in content.roles:
            raise ContentError(
                f"template '{template.id}' uses unknown role '{template.role}'; "
                "defined roles are: " + ", ".join(sorted(content.roles)),
                where,
            )
        if template.name_generator and template.name_generator not in content.name_generators:
            raise ContentError(
                f"unknown name generator '{template.name_generator}'", where
            )
        if template.dialogue and content.dialogue.get(template.dialogue) is None:
            raise ContentError(f"unknown dialogue '{template.dialogue}'", where)
        for entry in template.loadout:
            if entry.item not in content.items:
                raise ContentError(f"loadout names unknown item '{entry.item}'", where)
        for job_id in template.jobs:
            if job_id not in content.jobs:
                raise ContentError(f"template offers unknown job '{job_id}'", where)
        if template.trade is not None:
            for entry in template.trade.stock:
                if entry.item not in content.items:
                    raise ContentError(f"trade stock names unknown item '{entry.item}'", where)
            categories = {item.category for item in content.items.values()}
            for key, _rate in template.trade.buys:
                if key not in content.items and key not in categories:
                    raise ContentError(
                        f"trade.buys names '{key}', which is neither an item nor an item category; "
                        "categories are: " + ", ".join(sorted(categories)),
                        where,
                    )

    for note in content.comms.notes.values():
        if note.loot:
            content.loot.require(note.loot, f"{content.source}/comms.json.notes[{note.id}]")

    for weapon in (item for item in content.items.values() if item.is_weapon):
        if weapon.weapon.ammo and weapon.weapon.ammo not in content.items:
            raise ContentError(
                f"weapon '{weapon.id}' fires unknown ammo '{weapon.weapon.ammo}'",
                f"{content.source}/items.json",
            )

    for zone in content.maps.values():
        where = f"{content.source}/maps/{zone.id}.json"
        for template_id, count in zone.quotas.items():
            if template_id not in content.templates:
                raise ContentError(
                    f"population quota names unknown template '{template_id}'",
                    f"{where}.population.quotas",
                )
            if count and not zone.spawn_tags:
                warnings.append(
                    f"map '{zone.id}' sets quotas but no population.spawn_tags, "
                    "so migrants will spawn on faction-owned nodes only"
                )
        for spawn in zone.ambient_spawns:
            for template_id, _weight in spawn.templates:
                if template_id not in content.templates:
                    raise ContentError(
                        f"ambient spawn names unknown template '{template_id}'",
                        f"{where}.ambient_spawns",
                    )
            if spawn.tags and not zone.with_any_tag(spawn.tags):
                warnings.append(
                    f"map '{zone.id}' has an ambient spawn for tag(s) "
                    f"{', '.join(spawn.tags)} but no location carries them"
                )
        for location in zone:
            node_path = f"{where}.locations[{location.id}]"
            if location.owner:
                factions.require(location.owner, node_path)
            if location.loot_table:
                content.loot.require(location.loot_table, node_path)
            if location.artifact_table:
                content.loot.require(location.artifact_table, node_path)
            for directive in location.spawns:
                if directive.template not in content.templates:
                    raise ContentError(
                        f"location places unknown template '{directive.template}'", node_path
                    )
            if location.transition is not None:
                target = content.maps.get(location.transition.map_id)
                if target is None:
                    raise ContentError(
                        f"transition points at unknown map '{location.transition.map_id}'",
                        node_path,
                    )
                if location.transition.entry and location.transition.entry not in target.locations:
                    raise ContentError(
                        f"transition entry '{location.transition.entry}' does not exist "
                        f"in map '{target.id}'",
                        node_path,
                    )
            if not location.neighbors and location.transition is None:
                warnings.append(
                    f"location '{zone.id}:{location.id}' has no links and no transition; "
                    "nothing can reach it"
                )

    for table_id in filter(None, (
        content.balance.world.default_loot_table,
        content.balance.combat.corpse_bonus_table,
    )):
        content.loot.require(table_id, f"{content.source}/balance.json")

    for faction_id in content.balance.combat.reinforcement.on_death_of_factions:
        factions.require(faction_id, f"{content.source}/balance.json.combat.reinforcement")

    for job in content.jobs.values():
        where = f"{content.source}/jobs.json.jobs[{job.id}]"
        for faction_id in job.target_factions:
            factions.require(faction_id, where)
        for template_id in job.target_templates:
            if template_id not in content.templates:
                raise ContentError(f"job targets unknown template '{template_id}'", where)
        for item_id in job.items + ((job.item,) if job.item else ()):
            if item_id not in content.items:
                raise ContentError(f"job names unknown item '{item_id}'", where)
        if job.loot_table:
            content.loot.require(job.loot_table, where)
        for required in job.requires:
            if required not in content.jobs:
                raise ContentError(f"job requires unknown job '{required}'", where)
        for excluded in job.excludes:
            if excluded not in content.jobs:
                raise ContentError(f"job excludes unknown job '{excluded}'", where)
        if job.to is not None:
            target = content.maps.get(job.to[0])
            if target is None or job.to[1] not in target.locations:
                raise ContentError(f"job destination {job.to[0]}:{job.to[1]} does not exist", where)
        if job.to_tags and not any(zone.with_any_tag(job.to_tags) for zone in content.maps.values()):
            warnings.append(f"job '{job.id}' targets tags {', '.join(job.to_tags)} that no location has")
        if not any(job.id in t.jobs for t in content.templates.values()):
            warnings.append(f"job '{job.id}' is not offered by any template")

    start = content.start
    start_path = f"{content.source}/manifest.json.start"
    factions.require(start.faction, start_path)
    zone = content.maps.get(start.map_id)
    if zone is None:
        raise ContentError(f"start map '{start.map_id}' does not exist", start_path)
    if start.location_id not in zone.locations:
        raise ContentError(
            f"start location '{start.location_id}' does not exist in map '{zone.id}'",
            start_path,
        )
    for entry in start.loadout:
        if entry.item not in content.items:
            raise ContentError(f"start loadout names unknown item '{entry.item}'", start_path)

    for zone in content.maps.values():
        taken: dict[tuple[float, float], str] = {}
        for location in zone:
            if location.pos is None:
                continue
            if location.pos in taken:
                raise ContentError(
                    f"locations '{taken[location.pos]}' and '{location.id}' share map position "
                    f"{list(location.pos)}; they would be drawn on top of each other",
                    f"{content.source}/maps/{zone.id}.json",
                )
            taken[location.pos] = location.id

    unreachable = _unreachable(content)
    if unreachable:
        shown = ", ".join(unreachable[:8]) + (" ..." if len(unreachable) > 8 else "")
        warnings.append(f"{len(unreachable)} location(s) cannot be reached from the start: {shown}")

    return warnings


def _unreachable(content: Content) -> list[str]:
    """Every map:location the player can never walk to from the start."""
    start = (content.start.map_id, content.start.location_id)
    seen = {start}
    frontier = [start]
    while frontier:
        map_id, location_id = frontier.pop()
        location = content.maps[map_id].locations[location_id]
        steps = [(map_id, other) for other in location.neighbors]
        transition = location.transition
        if transition is not None and transition.map_id in content.maps:
            target = content.maps[transition.map_id]
            if transition.entry and transition.entry in target.locations:
                steps.append((target.id, transition.entry))
            else:
                steps += [(target.id, gate.id) for gate in target.gateways()]
        for step in steps:
            if step not in seen:
                seen.add(step)
                frontier.append(step)
    return [
        f"{zone.id}:{location.id}"
        for zone in content.maps.values()
        for location in zone
        if (zone.id, location.id) not in seen
    ]


def load(pack_path: str | Path, root: str | Path | None = None) -> Content:
    """Load a content pack and everything it requires.

    Args:
        pack_path: Directory containing ``manifest.json``.
        root: Directory searched for required packs. Defaults to the pack's parent.

    Returns:
        A fully cross-validated :class:`Content`.

    Raises:
        ContentError: If any file is malformed or any id fails to resolve. The
            message names the file and field so the author can fix it directly.
    """
    pack_dir = Path(pack_path).resolve()
    if not pack_dir.is_dir():
        raise ContentError(f"content pack directory not found: {pack_dir}", str(pack_dir))
    search_root = Path(root).resolve() if root else pack_dir.parent

    raw = _RawPack()
    _absorb_pack(pack_dir, raw, set(), search_root)

    source = pack_dir.name
    items = {}
    for entry in raw.items:
        definition = parse_item(s.obj(entry, f"{source}/items.json"), f"{source}/items.json")
        items[definition.id] = definition

    maps = {}
    for map_id, (document, where) in raw.maps.items():
        maps[map_id] = parse_map(document, where)
    _link_reciprocal_transitions(maps)

    content = Content(
        packs=tuple(raw.pack_ids),
        balance=parse_balance(raw.balance, f"{source}/balance.json"),
        factions=parse_factions(raw.factions, f"{source}/factions.json"),
        items=items,
        loot=parse_loot(raw.loot, f"{source}/loot.json"),
        roles=parse_roles(raw.entities, f"{source}/entities.json"),
        templates=parse_templates(raw.entities, f"{source}/entities.json"),
        name_generators=parse_name_generators(raw.entities, f"{source}/entities.json"),
        dialogue=parse_dialogue(raw.dialogue, f"{source}/dialogue.json"),
        maps=maps,
        start=_parse_start(raw.start, f"{source}/manifest.json"),
        source=source,
        jobs=parse_jobs({"jobs": raw.jobs}, f"{source}/jobs.json"),
        comms=parse_comms(raw.comms, f"{source}/comms.json"),
        name=raw.name,
        description=raw.description,
    )
    content.warnings = tuple(_cross_validate(content))
    return content
