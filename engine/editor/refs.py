"""Finding and renaming ids across a pack's raw JSON.

An id is defined in one place (an item's ``"id"``, a loot table's key, a
location in a map) and referred to from many: loot entries, loadouts, jobs,
map links, borders, the manifest's start. Both directions use the field rules
in :mod:`.catalog`, so "what refers to the revolver?" and "rename the revolver
everywhere" agree with the dropdowns the forms show.

Locations are only unique within their map, so a location is always named
together with its map (``scope``). A ``links`` entry refers to a place on the
map whose file it is in; ``entry`` and ``location`` refer to a place on the
map named next to them (``"map": ...``).
"""
from __future__ import annotations

from typing import Any, Iterator

# DEFINES: where each collection's ids are defined, section -> {key: collection}.
from .catalog import DEFINES, FILE_REFS, KEY_REFS, REFS

# Collections whose ids can be renamed (free-form tags and categories can't).
RENAMEABLE = {"items", "jobs", "factions", "templates", "roles", "name_generators", "loot", "dialogues", "maps", "locations"}


def ref_for(section: str, key: str) -> str | None:
    overrides = FILE_REFS.get(section, {})
    if key in overrides:
        return overrides[key]
    return REFS.get(key)


def _norm(value: Any) -> str:
    return value.strip().lower() if isinstance(value, str) else ""


def _file_map(section: str, data: Any) -> str:
    if section == "maps" and isinstance(data, dict):
        return _norm(data.get("id"))
    return ""


def _scope_of(key: str, holder: dict, file_map: str) -> str:
    """The map a location reference in ``holder[key]`` points into."""
    if key == "links":
        return file_map
    return _norm(holder.get("map")) or file_map


def _walk(section: str, data: Any, collection: str, ident: str, scope: str) -> Iterator[tuple[list, str]]:
    """Every reference to ``ident``: (json path, how) where how is value/item/key."""
    file_map = _file_map(section, data)

    def visit(node: Any, path: list, parent_key: str | None) -> Iterator[tuple[list, str]]:
        if isinstance(node, dict):
            key_ref = KEY_REFS.get(parent_key or "")
            # relations is two levels deep: {"loner": {"bandit": -1}}.
            if parent_key in ("relations", "_relations_inner"):
                key_ref = "factions"
            if key_ref == collection:
                for key in node:
                    if _norm(key) == ident:
                        yield path + [key], "key"
            for key, value in node.items():
                child = path + [key]
                target = ref_for(section, key)
                # faction_defaults maps factions to dialogue ids.
                if parent_key == "faction_defaults":
                    target = "dialogues"
                if target == collection and (collection != "locations" or _scope_of(key, node, file_map) == scope):
                    if isinstance(value, str) and _norm(value) == ident:
                        yield child, "value"
                    elif isinstance(value, list):
                        for index, item in enumerate(value):
                            if isinstance(item, str) and _norm(item) == ident:
                                yield child + [index], "value"
                inner = "_relations_inner" if parent_key == "relations" else key
                yield from visit(value, child, inner)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                yield from visit(item, path + [index], parent_key)

    yield from visit(data, [], None)


def _definitions(section: str, data: Any, collection: str, ident: str, scope: str) -> Iterator[tuple[list, str]]:
    """Where ``ident`` itself is defined in this file."""
    if not isinstance(data, dict):
        return
    if collection == "maps":
        if section == "maps" and _norm(data.get("id")) == ident:
            yield ["id"], "value"
        return
    if collection == "locations" and _file_map(section, data) != scope:
        return
    for key, defined in DEFINES.get(section, {}).items():
        if defined != collection:
            continue
        group = data.get(key)
        if isinstance(group, list):
            for index, entry in enumerate(group):
                if isinstance(entry, dict) and _norm(entry.get("id")) == ident:
                    yield [key, index, "id"], "value"
        elif isinstance(group, dict):
            for name in group:
                if _norm(name) == ident:
                    yield [key, name], "key"


def find(section: str, data: Any, collection: str, ident: str, scope: str = "") -> list[list]:
    """JSON paths of every reference to ``ident`` (not its definition)."""
    return [path for path, _how in _walk(section, data, collection, _norm(ident), _norm(scope))]


def defines(section: str, data: Any, collection: str, ident: str, scope: str = "") -> bool:
    return any(True for _ in _definitions(section, data, collection, _norm(ident), _norm(scope)))


def _container(data: Any, path: list) -> Any:
    for part in path[:-1]:
        data = data[part]
    return data


def rename(section: str, data: Any, collection: str, old: str, new: str, scope: str = "") -> int:
    """Rename ``old`` to ``new`` in place, definition and references. Returns the count.

    Location references name their map next to them, so renaming a map keeps
    them pointing at the right place.
    """
    old, scope = _norm(old), _norm(scope)
    hits = list(_definitions(section, data, collection, old, scope)) + list(_walk(section, data, collection, old, scope))
    # Keys are renamed after values, deepest first, so earlier paths stay valid.
    for path, how in sorted(hits, key=lambda hit: (hit[1] == "key", -len(hit[0]))):
        holder = _container(data, path)
        last = path[-1]
        if how == "key":
            holder_items = list(holder.items())
            holder.clear()
            for key, value in holder_items:
                holder[new if key == last else key] = value
        else:
            holder[last] = new
    return len(hits)


def describe(data: Any, path: list) -> str:
    """A readable path: ``templates[mother_hask].loadout[0].item``."""
    out = ""
    node = data
    for part in path:
        if isinstance(part, int):
            label = str(part)
            element = node[part] if isinstance(node, list) and part < len(node) else None
            if isinstance(element, dict) and isinstance(element.get("id"), str):
                label = element["id"]
            out += f"[{label}]"
        else:
            out += ("." if out else "") + str(part)
        try:
            node = node[part]
        except (KeyError, IndexError, TypeError):
            node = None
    return out


def entry_of(data: Any, path: list) -> dict | None:
    """Which entry of the editor's list a path falls in (the editor groups entries the same way)."""
    if not path or not isinstance(data, dict):
        return None
    group = path[0]
    value = data.get(group)
    if isinstance(value, list) and value and all(isinstance(e, dict) and "id" in e for e in value) and len(path) > 1:
        return {"group": group, "kind": "list", "key": path[1]}
    if isinstance(value, dict) and value and all(isinstance(v, dict) for v in value.values()) and len(path) > 1:
        return {"group": group, "kind": "dict", "key": path[1]}
    if isinstance(value, (dict, list)):
        return {"group": "", "kind": "section", "key": group}
    return {"group": "", "kind": "general", "key": "general"}
