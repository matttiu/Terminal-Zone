"""The New world wizard: turn a few answers into a pack that loads and plays.

Two kinds of pack come out of it:

* a **mod** requires an existing pack (like ``--new-pack``). Its first region
  joins the base world through a two-way border, and it may add factions and
  move the player's start.
* a **standalone** world requires nothing. The engine cannot run without AI
  roles, name generators and balance numbers, so those are copied from a pack
  the author picks, with a starter kit of items: the source's starting gear and
  the loot tables balance names. Everything else is the author's.

Either way the result is checked with the real loader before it is handed
over; a pack that would not load is removed again.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from ..content import loader
from ..errors import ContentError
from . import jsontext

LAYOUTS = ("path", "loop", "hub")


class WizardError(ValueError):
    pass


def slug(text: str, fallback: str = "") -> str:
    out = re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")
    return out or fallback


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(jsontext.format_new(data), encoding="utf-8")


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _unique(base: str, taken: set[str]) -> str:
    ident, n = base, 2
    while ident in taken:
        ident, n = f"{base}_{n}", n + 1
    taken.add(ident)
    return ident


# ------------------------------------------------------------------ the region

def region_layout(count: int, layout: str) -> tuple[list[list[int]], list[tuple[int, int]]]:
    """Grid positions and links for ``count`` places.

    path: a winding trail, four places per row. loop: the same trail, closed.
    hub: the first place in the middle, the rest around it.
    """
    if layout == "hub" and count > 2:
        ring = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
        pos = [[1, 1]] + [[1 + dx, 1 + dy] for dx, dy in ring[: count - 1]]
        # Places beyond the eight around the hub trail off to the right.
        pos += [[3 + i, 1] for i in range(max(0, count - 1 - len(ring)))]
        links = [(0, i) for i in range(1, min(count, len(ring) + 1))]
        links += [(i - 1 if i > len(ring) + 1 else 4, i) for i in range(len(ring) + 1, count)]
        return pos, links
    pos = []
    for i in range(count):
        row, col = divmod(i, 4)
        pos.append([col if row % 2 == 0 else 3 - col, row])
    links = [(i, i + 1) for i in range(count - 1)]
    if layout == "loop" and count > 2:
        links.append((count - 1, 0))
    return pos, links


def _region(spec: dict, taken_maps: set[str]) -> tuple[dict, str, str, str]:
    """The map file for the first region. Returns (map, map_id, start place, first place)."""
    region = spec.get("region") or {}
    name = str(region.get("name") or "First Region").strip()
    map_id = _unique(slug(region.get("id") or name, "first_region"), taken_maps)
    places = [p for p in region.get("places") or [] if str(p.get("name") or "").strip()]
    if not places:
        places = [{"name": "Way In"}, {"name": "Camp", "shelter": True, "start": True}, {"name": "Ruins"}]
    layout = region.get("layout") if region.get("layout") in LAYOUTS else "path"
    pos, links = region_layout(len(places), layout)
    taken: set[str] = set()
    locations = []
    for i, place in enumerate(places):
        pname = str(place["name"]).strip()
        loc: dict[str, Any] = {
            "id": _unique(slug(place.get("id") or pname, f"place_{i + 1}"), taken),
            "name": pname,
            "pos": pos[i],
            "description": str(place.get("description") or "").strip() or f"Describe {pname}.",
            "tags": [],
            "links": [],
        }
        if place.get("shelter"):
            loc["shelter"] = True
            loc["tags"].append("home")
        if place.get("owner"):
            loc["owner"] = str(place["owner"])
        locations.append(loc)
    for a, b in links:
        locations[a]["links"].append(locations[b]["id"])
    locations[0]["tags"].insert(0, "gateway")
    start = next((locations[i]["id"] for i, p in enumerate(places) if p.get("start")), None)
    if start is None:
        start = next((l["id"] for l in locations if l.get("shelter")), locations[0]["id"])
    data = {
        "id": map_id,
        "name": name,
        "description": str(region.get("description") or "").strip() or f"Describe {name}.",
        "population": {"quotas": {}, "spawn_tags": ["gateway"]},
        "ambient_spawns": [],
        "locations": locations,
    }
    return data, map_id, start, locations[0]["id"]


# ----------------------------------------------------------------- factions

def _factions(spec: dict, existing: set[str]) -> tuple[list[dict], dict, list[str]]:
    """New factions, their relations block and the new ids, skipping ids the base already has."""
    out: list[dict] = []
    ids: list[str] = []
    taken = set(existing)
    for f in spec.get("factions") or []:
        name = str(f.get("name") or "").strip()
        if not name:
            continue
        ident = slug(f.get("id") or name)
        if ident in taken:
            continue
        taken.add(ident)
        entry: dict[str, Any] = {"id": ident, "name": name, "color": str(f.get("color") or "white")}
        if f.get("playable"):
            entry["playable"] = True
        if f.get("territory_label"):
            entry["territory_label"] = str(f["territory_label"])
        out.append(entry)
        ids.append(ident)
    relations: dict[str, dict[str, int]] = {}
    for key, value in (spec.get("relations") or {}).items():
        a, _, b = str(key).partition("|")
        if not a or not b or a == b or value not in (-1, 1):
            continue
        if a not in taken or b not in taken:
            continue
        relations.setdefault(a, {})[b] = value
    return out, relations, ids


# --------------------------------------------------------- starter content

def _starter_items(source: Any, start_items: list[str]) -> tuple[set[str], dict]:
    """Items and loot tables a standalone world copies so balance and the start work."""
    tables: dict[str, Any] = {}
    for table_id in filter(None, (source.balance.world.default_loot_table, source.balance.combat.corpse_bonus_table)):
        table = source.loot.get(table_id)
        if table is not None:
            tables[table_id] = table
    items = set(start_items)
    for table in tables.values():
        items.update(entry.item for entry in table.entries)
    # A weapon is no use without what it fires.
    for item_id in list(items):
        item = source.items.get(item_id)
        if item is not None and item.weapon is not None and item.weapon.ammo:
            items.add(item.weapon.ammo)
    return {i for i in items if i in source.items}, tables


def _raw_entries(pack_dirs: list[Path], section: str, list_key: str, ids: set[str]) -> list[dict]:
    """The JSON of named entries as the source packs wrote them (later packs win)."""
    found: dict[str, dict] = {}
    for pack_dir in pack_dirs:
        manifest = _read(pack_dir / loader.MANIFEST)
        for pattern in (manifest.get("files") or {}).get(section, []):
            for path in sorted(pack_dir.glob(pattern)):
                data = _read(path)
                for entry in data.get(list_key, []) if isinstance(data, dict) else []:
                    if isinstance(entry, dict) and str(entry.get("id", "")).lower() in ids:
                        found[str(entry["id"]).lower()] = entry
    return [found[i] for i in sorted(found)]


def _raw_dict(pack_dirs: list[Path], section: str, key: str) -> dict:
    """A dict section (roles, name_generators, tables) merged across the source packs."""
    out: dict = {}
    for pack_dir in pack_dirs:
        manifest = _read(pack_dir / loader.MANIFEST)
        for pattern in (manifest.get("files") or {}).get(section, []):
            for path in sorted(pack_dir.glob(pattern)):
                data = _read(path)
                if isinstance(data, dict) and isinstance(data.get(key), dict):
                    out.update(data[key])
    return out


def _trader(pack_id: str, faction: str, roles: set[str], stock: list[str], dialogue_id: str) -> dict:
    return {
        "id": f"{pack_id}_trader",
        "name": "The Quartermaster",
        "display_type": "trader",
        "faction": faction,
        "role": "trader" if "trader" in roles else sorted(roles)[0],
        "unique": True,
        "health": 100,
        "dialogue": dialogue_id,
        "jobs": [f"{pack_id}_first_job"],
        "trade": {"stock": stock[:8], "purse": 400, "restock_turns": 60, "max_stock": 10},
    }


def _trader_dialogue() -> dict:
    return {
        "lines": [
            "Buying, selling. Mostly selling.",
            "You look like you need something. Everyone does.",
        ],
        "options": [
            {"text": "Show me what you have", "action": "trade"},
            {"text": "Any work?", "action": "jobs"},
            {"text": "Later", "action": "end"},
        ],
    }


def _first_job(pack_id: str, item: str) -> dict:
    return {
        "id": f"{pack_id}_first_job",
        "kind": "fetch",
        "title": "Supplies",
        "text": "Bring me {count} {item} and I'll pay you for the trouble.",
        "items": [item],
        "count": [1, 2],
        "reward": [40, 80],
        "renown": 1,
    }


# -------------------------------------------------------------------- create

def create(root: Path, spec: dict, packs_root: Path | None = None) -> str:
    """Create the pack ``spec`` describes inside ``root``. Returns its folder name.

    ``packs_root`` is where the base or source pack lives (defaults to ``root``).
    """
    root = Path(root)
    name = str(spec.get("name") or "").strip()
    if not name:
        raise WizardError("give the world a name")
    pack_id = slug(spec.get("id") or name)
    if not pack_id:
        raise WizardError("the id needs at least one letter or digit")
    target = root / pack_id
    if target.exists():
        raise WizardError(f"a folder called '{pack_id}' already exists in {root}")
    kind = spec.get("kind") if spec.get("kind") in ("mod", "standalone") else "mod"
    base = str(spec.get("base") or "")
    search = Path(packs_root or root)
    if not base or not (search / base / loader.MANIFEST).is_file():
        raise WizardError(f"pick a pack to build on (no pack called '{base}')")
    try:
        source = loader.load(search / base, root=search)
    except ContentError as error:
        raise WizardError(f"'{base}' does not load, so nothing can be built on it: {error}") from error
    try:
        if kind == "mod":
            _create_mod(target, pack_id, name, spec, base, source)
        else:
            _create_standalone(target, pack_id, name, spec, base, source, search)
        loader.load(target, root=search)  # Prove it works before handing it over.
    except ContentError as error:
        shutil.rmtree(target, ignore_errors=True)
        raise WizardError(f"the new world would not load: {error}") from error
    except Exception:
        shutil.rmtree(target, ignore_errors=True)
        raise
    return pack_id


def _start_block(spec: dict) -> dict:
    start = spec.get("start") or {}
    out: dict[str, Any] = {}
    if str(start.get("name") or "").strip():
        out["name"] = str(start["name"]).strip()
    for key in ("money", "health"):
        if isinstance(start.get(key), (int, float)) and not isinstance(start.get(key), bool):
            out[key] = int(start[key])
    loadout = []
    for entry in start.get("loadout") or []:
        item = str((entry or {}).get("item") or "").strip().lower()
        if not item:
            continue
        try:
            count = max(1, int(entry.get("count") or 1))
        except (TypeError, ValueError):
            count = 1
        loadout.append({"item": item, "count": count} if count > 1 else {"item": item})
    if loadout or "loadout" in start:
        out["loadout"] = loadout
    return out


def _create_mod(target: Path, pack_id: str, name: str, spec: dict, base: str, source: Any) -> None:
    factions, relations, new_factions = _factions(spec, {f.id for f in source.factions.all()})
    region, map_id, start_place, gate = _region(spec, set(source.maps))
    connect = spec.get("connect") or {}
    join_map = str(connect.get("map") or source.start.map_id).lower()
    join_place = str(connect.get("location") or source.start.location_id).lower()
    if join_map not in source.maps or join_place not in source.maps[join_map].locations:
        join_map, join_place = source.start.map_id, source.start.location_id
    first = region["locations"][0]
    first["transition"] = {"map": join_map, "entry": join_place, "two_way": True}
    player_faction = str(spec.get("player_faction") or source.start.faction).lower()
    for loc in region["locations"]:
        if loc.get("shelter") and "owner" not in loc and player_faction in {f.id for f in source.factions.all()} | set(new_factions):
            loc["owner"] = player_faction

    files: dict[str, list[str]] = {"maps": ["maps/*.json"]}
    if factions or relations:
        files["factions"] = ["factions.json"]
        block: dict[str, Any] = {"factions": factions}
        if relations:
            block["relations"] = relations
        _write(target / "factions.json", block)
    if spec.get("starter", True):
        _starter_trader(target, pack_id, region, start_place, player_faction, source, files)

    manifest: dict[str, Any] = {
        "id": pack_id,
        "name": name,
        "version": "0.1.0",
        "engine_api": 1,
        "description": str(spec.get("description") or "").strip() or f"A world built on {source.name or base}.",
        "requires": [base],
        "files": files,
    }
    start = _start_block(spec)
    if spec.get("start_here"):
        start["map"] = map_id
        start["location"] = start_place
        if player_faction != source.start.faction:
            start["faction"] = player_faction
    if start:
        manifest["start"] = start
    _write(target / loader.MANIFEST, manifest)
    _write(target / "maps" / f"{map_id}.json", region)


def _starter_trader(target: Path, pack_id: str, region: dict, place: str, faction: str,
                    source: Any, files: dict[str, list[str]], items: set[str] | None = None) -> None:
    """A trader at the start place with stock, a dialogue and one job."""
    pool = sorted(items if items is not None else source.items)
    usable = [i for i in pool if any(e.op in ("heal", "feed") for e in source.items[i].effects)] or pool
    if not usable:
        return
    stock = usable[:8]
    dialogue_id = f"{pack_id}_trader_talk"
    _write(target / "entities.json", {"templates": [_trader(pack_id, faction, set(source.roles), stock, dialogue_id)]})
    _write(target / "dialogue.json", {"dialogues": {dialogue_id: _trader_dialogue()}})
    _write(target / "jobs.json", {"jobs": [_first_job(pack_id, usable[0])]})
    files.setdefault("entities", ["entities.json"])
    files["dialogue"] = ["dialogue.json"]
    files["jobs"] = ["jobs.json"]
    for loc in region["locations"]:
        if loc["id"] == place:
            loc.setdefault("entities", []).append({"template": f"{pack_id}_trader", "respawn_turns": 60})
            if "market" not in loc["tags"]:
                loc["tags"].append("market")


def _create_standalone(target: Path, pack_id: str, name: str, spec: dict, base: str,
                       source: Any, search: Path) -> None:
    chain = [search / p for p in source.packs]
    factions, relations, ids = _factions(spec, set())
    if not factions:
        factions = [{"id": "drifter", "name": "Drifter", "color": "green", "playable": True}]
        ids = ["drifter"]
    player_faction = str(spec.get("player_faction") or "").lower()
    if player_faction not in ids:
        player_faction = next((f["id"] for f in factions if f.get("playable")), ids[0])
    for f in factions:
        if f["id"] == player_faction:
            f["playable"] = True
    region, map_id, start_place, _gate = _region(spec, set())
    for loc in region["locations"]:
        if loc.get("shelter") and "owner" not in loc:
            loc["owner"] = player_faction

    start = _start_block(spec)
    default_gear = [_gear(e) for e in source.start.loadout]
    loadout = start.get("loadout", default_gear)
    items, tables = _starter_items(source, [e["item"] for e in loadout])
    loadout = [e for e in loadout if e["item"] in items]

    # Rules copied from the source, so the world plays before anything is tuned.
    target.mkdir(parents=True)
    balance_src = next((p for d in reversed(chain) for p in _section_files(d, "balance")), None)
    if balance_src is None:
        raise WizardError(f"'{base}' has no balance file to copy")
    balance_text = balance_src.read_text(encoding="utf-8")
    balance = json.loads(balance_text)
    reinforcement = ((balance.get("combat") or {}).get("reinforcement") or {})
    if reinforcement.get("on_death_of_factions"):
        balance["combat"]["reinforcement"]["on_death_of_factions"] = [
            f for f in reinforcement["on_death_of_factions"] if f in ids
        ]
        balance_text = jsontext.update(balance_text, balance)
    (target / "balance.json").write_text(balance_text, encoding="utf-8")
    _write(target / "entities.json", {
        "name_generators": _raw_dict(chain, "entities", "name_generators"),
        "roles": _raw_dict(chain, "entities", "roles"),
        "templates": [],
    })
    block: dict[str, Any] = {"symmetric_relations": True, "default_relation": 0, "factions": factions}
    if relations:
        block["relations"] = relations
    _write(target / "factions.json", block)
    _write(target / "items.json", {"items": _raw_entries(chain, "items", "items", items)})
    raw_tables = _raw_dict(chain, "loot", "tables")
    _write(target / "loot.json", {"tables": {t: raw_tables[t] for t in sorted(tables) if t in raw_tables}})

    files = {
        "balance": ["balance.json"],
        "factions": ["factions.json"],
        "items": ["items.json"],
        "loot": ["loot.json"],
        "entities": ["entities.json"],
        "maps": ["maps/*.json"],
    }
    if spec.get("starter", True):
        _starter_trader(target, pack_id, region, start_place, player_faction, source, files, items)
        # The trader file replaces the roles file written above: put both together.
        trader = _read(target / "entities.json")
        _write(target / "entities.json", {
            "name_generators": _raw_dict(chain, "entities", "name_generators"),
            "roles": _raw_dict(chain, "entities", "roles"),
            "templates": trader.get("templates", []),
        })
    start.update({"faction": player_faction, "map": map_id, "location": start_place, "loadout": loadout})
    start.setdefault("name", "You")
    start.setdefault("health", 100)
    start.setdefault("money", 150)
    manifest = {
        "id": pack_id,
        "name": name,
        "version": "0.1.0",
        "engine_api": 1,
        "description": str(spec.get("description") or "").strip() or "A new world.",
        "files": files,
        "start": start,
    }
    _write(target / loader.MANIFEST, manifest)
    _write(target / "maps" / f"{map_id}.json", region)


def _gear(entry: Any) -> dict:
    """A loadout entry as the manifest writes it."""
    low, high = entry.count
    if low == high:
        return {"item": entry.item, "count": low} if low > 1 else {"item": entry.item}
    return {"item": entry.item, "count": [low, high]}


def _section_files(pack_dir: Path, section: str) -> list[Path]:
    manifest = _read(pack_dir / loader.MANIFEST)
    out: list[Path] = []
    for pattern in (manifest.get("files") or {}).get(section, []):
        out += sorted(pack_dir.glob(pattern))
    return out


def options(root: Path, packs_root: Path | None = None) -> dict:
    """What the wizard offers for a base pack: factions, starting gear, items, places to join."""
    search = Path(packs_root or root)
    out = {}
    for pack_dir in sorted(p for p in search.iterdir() if (p / loader.MANIFEST).is_file()):
        try:
            content = loader.load(pack_dir, root=search)
        except ContentError:
            continue
        out[pack_dir.name] = {
            "factions": [{"id": f.id, "name": f.name, "color": f.color, "playable": f.playable}
                         for f in content.factions.all()],
            "start": {
                "faction": content.start.faction, "map": content.start.map_id,
                "location": content.start.location_id, "money": content.start.money,
                "health": content.start.health,
                "loadout": [{"item": e.item, "count": e.count[0]} for e in content.start.loadout],
            },
            "items": [{"id": i.id, "name": i.name, "category": i.category} for i in content.items.values()],
            "places": [{"map": z.id, "map_name": z.name, "id": l.id, "name": l.name}
                       for z in content.maps.values() for l in z],
            "roles": sorted(content.roles),
        }
    return out
