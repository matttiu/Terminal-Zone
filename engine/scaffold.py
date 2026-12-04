"""``--new-pack``: write a small, working mod for someone to start editing.

The new pack builds on another one (the default world unless ``--content`` says
otherwise) and attaches a three-place map to it through a single border at the
base pack's starting location. It has one item, one character with one job and
one loot table, so every kind of file a modder will touch is there, filled in,
and passing validation from the first run.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .content import loader
from .errors import ContentError


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def create_pack(target: Path, base: Path) -> Path:
    """Create a mod at ``target`` requiring the pack at ``base``. Returns ``target``."""
    target = Path(target)
    if target.exists() and any(target.iterdir()):
        raise ContentError("refusing to write into a folder that is not empty", str(target))
    base_content = loader.load(base)
    base_id = base_content.packs[-1]
    pack_id = re.sub(r"[^a-z0-9_]", "_", target.name.lower()).strip("_") or "my_pack"
    start = base_content.start
    start_zone = base_content.zone(start.map_id)
    faction = start.faction
    currency = base_content.balance.economy.currency_name
    map_id = f"{pack_id}_map"
    # Something the base world already has, so the job can be done on day one.
    fetch_item = next(
        (i.id for i in base_content.items.values() if any(e.op in ("heal", "feed") for e in i.effects)),
        next(iter(base_content.items)),
    )

    _write(target / "manifest.json", {
        "id": pack_id,
        "name": target.name.replace("_", " ").title(),
        "version": "0.1.0",
        "engine_api": 1,
        "description": f"A new pack built on {base_id}. Edit anything; run --validate after every change.",
        "requires": [base_id],
        "files": {
            "items": ["items.json"],
            "loot": ["loot.json"],
            "entities": ["entities.json"],
            "jobs": ["jobs.json"],
            "maps": ["maps/*.json"],
        },
    })
    _write(target / "items.json", {"items": [{
        "id": f"{pack_id}_trinket", "name": "Odd Trinket", "category": "salvage",
        "weight": 0.2, "value": 60, "description": "Your first item. Change everything about it.",
    }]})
    _write(target / "loot.json", {"tables": {f"{pack_id}_cache": {
        "nothing_weight": 40,
        "entries": [{"item": f"{pack_id}_trinket", "weight": 20}, {"item": fetch_item, "weight": 40}],
    }}})
    _write(target / "entities.json", {"templates": [{
        "id": f"{pack_id}_hermit", "name": "The Hermit", "display_type": "hermit",
        "faction": faction, "role": "trader" if "trader" in base_content.roles else sorted(base_content.roles)[0],
        "unique": True, "health": 100, "jobs": [f"{pack_id}_supplies"],
        "trade": {"stock": [f"{pack_id}_trinket"], "purse": 300, "restock_turns": 60, "max_stock": 6},
    }]})
    _write(target / "jobs.json", {"jobs": [{
        "id": f"{pack_id}_supplies", "kind": "fetch", "title": "Supplies for the Hermit",
        "text": "Bring me {count} {item} and I'll make it worth your while.",
        "items": [fetch_item], "count": [1, 2], "reward": [40, 80], "renown": 1,
    }]})
    _write(target / "maps" / f"{map_id}.json", {
        "id": map_id,
        "name": "New Ground",
        "description": f"Three places, reached from {start_zone.get(start.location_id).name}. Grow it from here.",
        "population": {"quotas": {}, "spawn_tags": ["gateway"]},
        "ambient_spawns": [],
        "locations": [
            {"id": "trailhead", "pos": [0, 1], "name": "Trailhead",
             "description": "Where your map joins the world. The border back is always here.",
             "tags": ["gateway"], "links": ["hermit_hut"],
             "transition": {"map": start.map_id, "entry": start.location_id, "two_way": True}},
            {"id": "hermit_hut", "pos": [1, 1], "name": "Hermit's Hut",
             "description": "A shack with a lamp in the window. The Hermit has work.",
             "owner": faction, "shelter": True, "tags": ["market", "home"], "links": ["old_cache"],
             "entities": [{"template": f"{pack_id}_hermit", "respawn_turns": 60}]},
            {"id": "old_cache", "pos": [2, 1], "name": "Old Cache",
             "description": f"A dug-out cache. Scavenge it; its finds come from loot.json.",
             "resources": 3, "loot_table": f"{pack_id}_cache", "tags": ["hotspot"], "links": []},
        ],
    })
    (target / "README.md").write_text(
        f"# {target.name}\n\n"
        f"A pack built on `{base_id}`. Play it with\n\n"
        f"    python main.py --content {target.as_posix()}\n\n"
        f"and check it after every edit with\n\n"
        f"    python main.py --content {target.as_posix()} --validate\n\n"
        f"Your map joins the world at **{start_zone.get(start.location_id).name}** "
        f"({start_zone.name}). Prices are in {currency}. The game's readme documents every field.\n",
        encoding="utf-8",
    )
    loader.load(target, root=base.parent)  # Prove it works before handing it over.
    return target
