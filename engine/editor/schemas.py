"""JSON Schema files for content packs, built from the editor's field catalog.

``python main.py --export-schemas DIR`` writes one schema per kind of pack
file. Point a code editor at them (VS Code's ``json.schemas`` setting) to get
autocomplete, the same help text as the editor's ⓘ, and a squiggle on a
misspelt field or a wrong type, while editing JSON by hand.

The schemas describe shape only. The loader still has the final say on
anything that needs the whole pack, such as whether an id exists.
"""

from __future__ import annotations

import json
from pathlib import Path

from engine.editor import catalog

DRAFT = "http://json-schema.org/draft-07/schema#"

STRINGS = {"type": "array", "items": {"type": "string"}}
RANGE = {"oneOf": [{"type": "number"}, {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}],
         "description": "A number, or [low, high] for a random value in between."}
VOICELINES = {"type": "array", "items": {"oneOf": [{"type": "string"}, {"$ref": "#/definitions/comms_line"}]}}
ROWS = {
    "int": {"type": "integer"},
    "number": {"type": "number"},
    # a chatter kind: just its lines, or {"lines": [...], "replies": [...]}
    "chatter": {"oneOf": [VOICELINES, {"$ref": "#/definitions/chatter"}]},
    "lines": STRINGS,
    "color": {"type": "string"},
    "relations_row": {"type": "object", "additionalProperties": {"type": "integer", "minimum": -1, "maximum": 1}},
    "weights_row": {"type": "object", "additionalProperties": {"type": "number", "minimum": 0}},
}


def _ref(kind: str) -> dict:
    return {"$ref": f"#/definitions/{kind}"}


def field_schema(spec: dict) -> dict:
    """The schema of one catalog field."""
    t = spec["type"]
    if t == "int":
        out: dict = {"type": "integer"}
    elif t in ("number", "percent"):
        out = {"type": "number"}
    elif t == "bool":
        out = {"type": "boolean"}
    elif t in ("text", "longtext", "color", "ref"):
        out = {"type": "string"}
    elif t == "tags" and spec.get("single"):
        out = {"type": "string"}
    elif t in ("tags", "refs", "lines"):
        out = dict(STRINGS)
    elif t == "enum":
        # Some enums take any word (armour slots); list the usual ones for completion.
        options = list(spec.get("options", []))
        out = {"type": "string", "enum": options} if not spec.get("free") else {"type": "string", "examples": options}
    elif t == "voicelines":
        out = dict(VOICELINES)
    elif t == "range":
        out = dict(RANGE)
    elif t == "pos":
        out = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    elif t == "object":
        out = _ref(spec["of"])
    elif t == "list":
        out = {"type": "array", "items": _ref(spec["of"])}
    elif t == "loadout":
        # An entry is {"item": ..., "count": ...} or just the item's id.
        out = {"type": "array", "items": {"oneOf": [{"type": "string"}, _ref("loadout_entry")]}}
    elif t == "dict":
        out = {"type": "object", "additionalProperties": _ref(spec["of"])}
    elif t == "keyed":
        out = {"type": "object", "additionalProperties": ROWS.get(spec.get("value", ""), {})}
        if spec.get("key_options"):
            out["propertyNames"] = {"enum": list(spec["key_options"])}
    else:
        out = {}
    if "min" in spec and out.get("type") in ("integer", "number"):
        out["minimum"] = spec["min"]
    if "max" in spec and out.get("type") in ("integer", "number"):
        out["maximum"] = spec["max"]
    if "$ref" in out:  # draft-07 ignores siblings of $ref; wrap to keep the help
        out = {"allOf": [out]}
    help_ = spec.get("help") or ""
    out["title"] = spec["label"]
    out["description"] = help_
    default = spec.get("default")
    if default is not None and not (isinstance(default, str) and t not in ("text", "longtext", "color", "ref", "enum")):
        out["default"] = default  # skip prose defaults such as "from id"
    return out


def kind_schema(name: str) -> dict:
    kind = catalog.KINDS[name]
    out: dict = {
        "type": "object",
        "title": kind.get("label", name),
        "description": kind.get("help", ""),
        "properties": {spec["key"]: field_schema(spec) for spec in kind["fields"]},
    }
    required = [spec["key"] for spec in kind["fields"] if spec.get("required")]
    if required:
        out["required"] = required
    return out


def _definitions() -> dict:
    return {name: kind_schema(name) for name in catalog.KINDS}


def _file(title: str, description: str, root: dict) -> dict:
    out = {"$schema": DRAFT, "title": title, "description": description}
    out.update(root)
    out["definitions"] = _definitions()
    return out


def schemas() -> dict[str, dict]:
    """Every schema, by file name."""
    obj = lambda **props: {"type": "object", "properties": props}  # noqa: E731
    return {
        "manifest.schema.json": _file("Pack manifest", "manifest.json: what the pack is and which files it reads.",
                                      _ref("manifest")),
        "items.schema.json": _file("Items", "A file listed under 'items' in the manifest.",
                                   obj(items={"type": "array", "items": _ref("item")})),
        "factions.schema.json": _file("Factions", "A file listed under 'factions' in the manifest.",
                                      _ref("factions_file")),
        "loot.schema.json": _file("Loot tables", "A file listed under 'loot' in the manifest.",
                                  obj(tables={"type": "object", "additionalProperties": _ref("loot_table")})),
        "entities.schema.json": _file("Characters, roles and names", "A file listed under 'entities' in the manifest.",
                                      obj(templates={"type": "array", "items": _ref("template")},
                                          roles={"type": "object", "additionalProperties": _ref("role")},
                                          name_generators={"type": "object", "additionalProperties": _ref("name_generator")})),
        "dialogue.schema.json": _file("Dialogue", "A file listed under 'dialogue' in the manifest.",
                                      obj(dialogues={"type": "object", "additionalProperties": _ref("dialogue")},
                                          rumors={"type": "object", "description": "Rumour lines by kind, with {placeholders}."},
                                          faction_defaults={"type": "object", "additionalProperties": {"type": "string"},
                                                            "description": "Faction id → the dialogue its members use by default."})),
        "jobs.schema.json": _file("Jobs", "A file listed under 'jobs' in the manifest.",
                                  obj(jobs={"type": "array", "items": _ref("job")})),
        "map.schema.json": _file("Region", "A file listed under 'maps' in the manifest: one region.", _ref("map")),
        "balance.schema.json": _file("Rules", "A file listed under 'balance' in the manifest.", _ref("balance")),
        **({"comms.schema.json": _file("Radio", "A file listed under 'comms' in the manifest: chatter, signs, "
                                       "ambience and notes.", _ref("comms_file"))}
           if "comms_file" in catalog.KINDS else {}),
    }


# Which pack files each schema fits, as VS Code json.schemas fileMatch patterns.
FILE_MATCH = {
    "manifest.schema.json": ["content/*/manifest.json"],
    "items.schema.json": ["content/*/items*.json"],
    "factions.schema.json": ["content/*/factions*.json"],
    "loot.schema.json": ["content/*/loot*.json"],
    "entities.schema.json": ["content/*/entities*.json", "content/*/templates*.json"],
    "dialogue.schema.json": ["content/*/dialogue*.json"],
    "jobs.schema.json": ["content/*/jobs*.json", "content/*/quests*.json"],
    "map.schema.json": ["content/*/maps/*.json"],
    "balance.schema.json": ["content/*/balance*.json"],
    "comms.schema.json": ["content/*/comms*.json"],
}


def export(target: Path) -> list[Path]:
    """Write every schema plus a VS Code settings snippet into ``target``."""
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for name, schema in schemas().items():
        path = target / name
        path.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(path)
    snippet = {"json.schemas": [{"fileMatch": FILE_MATCH[name], "url": f"./{target.name}/{name}"} for name in schemas()]}
    path = target / "vscode-settings.json"
    path.write_text(json.dumps(snippet, indent=2) + "\n", encoding="utf-8")
    written.append(path)
    return written
