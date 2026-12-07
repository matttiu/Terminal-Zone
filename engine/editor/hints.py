"""What the editor knows about fields beyond their JSON type.

The forms are built from the data itself, so a mod's own files still open.
These hints only make them friendlier: which fields name an id from somewhere
else (and get a dropdown of real ids), which take one of a fixed set of words,
and which fields an entry may have that it does not use yet.

The engine's own constants are the source wherever they exist, so the editor
cannot drift from what the loader accepts.
"""
from __future__ import annotations

from ..model.dialogue import DIALOGUE_ACTIONS, OPTION_KEYS
from ..model.items import EFFECT_OPS
from ..model.jobs import JOB_KEYS, JOB_KINDS
from ..model.roles import ROLE_KEYS
from ..model.templates import TEMPLATE_KEYS
from ..model.world import LOCATION_KEYS, MAP_KEYS

# Field name -> the id collection its value (or each value in its list) names.
REFS = {
    "item": "items", "items": "items", "ammo": "items", "stock": "items",
    "faction": "factions", "owner": "factions", "target_factions": "factions",
    "on_death_of_factions": "factions",
    "template": "templates", "target_templates": "templates",
    "loot_table": "loot", "artifact_table": "loot", "default_loot_table": "loot",
    "corpse_bonus_table": "loot",
    "map": "maps",
    "links": "locations", "entry": "locations", "location": "locations",
    "dialogue": "dialogues",
    "role": "roles", "name_generator": "name_generators",
    "jobs": "jobs", "requires": "jobs", "excludes": "jobs",
    "category": "categories", "tags": "tags", "to_tags": "tags", "spawn_tags": "tags",
}

# The same field name meaning something else in one kind of file.
FILE_REFS = {
    # In a manifest, "files" maps each section name to file patterns, not ids.
    "manifest": {"requires": "packs", "items": None, "jobs": None, "maps": None,
                 "dialogue": None, "loot": None, "factions": None},
}

# Objects whose keys (not values) are ids.
KEY_REFS = {
    "quotas": "templates",
    "relations": "factions",
    "faction_defaults": "factions",
}

ENUMS = {
    "op": sorted(EFFECT_OPS),
    "kind": list(JOB_KINDS),
    "action": list(DIALOGUE_ACTIONS),
    "slot": ["body", "head"],
    "color": [
        "white", "grey50", "red", "bright_red", "green", "bright_green", "yellow",
        "bright_yellow", "blue", "bright_blue", "magenta", "bright_magenta", "cyan",
        "bright_cyan", "orange1", "dark_orange", "gold1", "purple", "steel_blue",
    ],
}

# Fields an entry of each collection can carry, for "add field".
KNOWN_KEYS = {
    "locations": list(LOCATION_KEYS),
    "templates": list(TEMPLATE_KEYS),
    "jobs": list(JOB_KEYS),
    "roles": list(ROLE_KEYS),
    "options": list(OPTION_KEYS),
    "map": list(MAP_KEYS),
}

# Fields worth a big text box rather than a one-line input.
LONG_TEXT = ["description", "text", "done_text", "success_line", "fail_line", "art"]

# What "+" starts a new entry as: the smallest entry the loader accepts, so a
# new entry loads straight away. "$faction" and friends are filled in by the
# page with an id that exists. Groups not listed start as a copy of the
# selected entry instead.
NEW_ENTRY = {
    "items": {"items": {"name": "New Item", "category": "misc", "weight": 1.0, "value": 10,
                        "description": "Describe the item."}},
    "jobs": {"jobs": {"kind": "visit", "title": "New job", "text": "Describe the job.",
                      "to_tags": ["$tag"], "reward": [50, 100]}},
    "factions": {"factions": {"name": "New Faction", "color": "white"}},
    "entities": {"templates": {"name": "New Character", "faction": "$faction", "role": "$role", "health": 100}},
    "loot": {"tables": {"entries": [{"item": "$item", "weight": 10}]}},
    "dialogue": {"dialogues": {"lines": ["Say something."]}},
    "maps": {"locations": {"name": "New Place", "description": "Describe this place.", "tags": [], "links": []}},
}

# Top-level objects that hold named entries even while empty (a new file).
ENTRY_GROUPS = ["items", "jobs", "factions", "templates", "locations", "tables", "dialogues", "roles", "name_generators"]

# Which collection the entries of each group define, so the page can ask
# what refers to one, or rename it everywhere.
DEFINES = {
    "items": {"items": "items"},
    "jobs": {"jobs": "jobs"},
    "factions": {"factions": "factions"},
    "entities": {"templates": "templates", "roles": "roles", "name_generators": "name_generators"},
    "loot": {"tables": "loot"},
    "dialogue": {"dialogues": "dialogues"},
    "maps": {"locations": "locations"},
}


def bundle() -> dict:
    return {
        "refs": REFS,
        "fileRefs": FILE_REFS,
        "keyRefs": KEY_REFS,
        "enums": ENUMS,
        "knownKeys": KNOWN_KEYS,
        "longText": LONG_TEXT,
        "newEntry": NEW_ENTRY,
        "entryGroups": ENTRY_GROUPS,
        "defines": DEFINES,
    }
