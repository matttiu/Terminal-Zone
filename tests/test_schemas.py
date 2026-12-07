"""The exported JSON Schemas accept every shipped pack file."""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path

from engine.editor import schemas

CONTENT = Path(__file__).resolve().parents[1] / "content"
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


def _check(value, schema: dict, root: dict, path: str) -> list[str]:
    """A small validator for the parts of draft-07 the export uses."""
    if "$ref" in schema:
        return _check(value, root["definitions"][schema["$ref"].rsplit("/", 1)[1]], root, path)
    errors: list[str] = []
    for sub in schema.get("allOf", []):
        errors += _check(value, sub, root, path)
    if "oneOf" in schema and not any(not _check(value, sub, root, path) for sub in schema["oneOf"]):
        errors.append(f"{path}: matches none of the allowed shapes")
    t = schema.get("type")
    if t == "integer" and (isinstance(value, bool) or not isinstance(value, int)):
        return errors + [f"{path}: expected a whole number, got {value!r}"]
    if t == "number" and (isinstance(value, bool) or not isinstance(value, (int, float))):
        return errors + [f"{path}: expected a number, got {value!r}"]
    if t in TYPES and not isinstance(value, TYPES[t]):
        return errors + [f"{path}: expected {t}, got {type(value).__name__}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} is not one of {schema['enum']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} is below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: {value} is above {schema['maximum']}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing '{key}'")
        props = schema.get("properties", {})
        for key, item in value.items():
            if key in props:
                errors += _check(item, props[key], root, f"{path}.{key}")
            elif "additionalProperties" not in schema and props:
                errors.append(f"{path}: '{key}' isn't a field the editor knows (add it to engine/editor/catalog.py)")
            elif "additionalProperties" in schema:
                if "propertyNames" in schema and key not in schema["propertyNames"]["enum"]:
                    errors.append(f"{path}: unexpected key '{key}'")
                errors += _check(item, schema["additionalProperties"], root, f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errors += _check(item, schema["items"], root, f"{path}[{i}]")
    return errors


def _schema_for(rel: str) -> str | None:
    for name, patterns in schemas.FILE_MATCH.items():
        if any(fnmatch.fnmatch("content/" + rel, p) for p in patterns):
            return name
    return None


def test_every_shipped_file_fits_its_schema():
    all_schemas = schemas.schemas()
    checked = 0
    problems = []
    for path in sorted(CONTENT.rglob("*.json")):
        rel = path.relative_to(CONTENT).as_posix()
        name = _schema_for(rel)
        if name is None or name not in all_schemas:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        problems += [f"{rel} {e}" for e in _check(data, all_schemas[name], all_schemas[name], "$")]
        checked += 1
    assert checked > 20
    assert not problems, "\n".join(problems[:30])


def test_schemas_catch_mistakes():
    schema = schemas.schemas()["items.schema.json"]
    good = {"items": [{"id": "knife", "name": "Knife", "category": "weapon", "weight": 1, "value": 5}]}
    assert not _check(good, schema, schema, "$")
    bad = {"items": [{"id": "knife", "weight": "heavy"}]}
    assert _check(bad, schema, schema, "$")


def test_export_writes_schemas_and_a_vscode_snippet(tmp_path):
    written = schemas.export(tmp_path / "schemas")
    names = {p.name for p in written}
    assert "manifest.schema.json" in names and "vscode-settings.json" in names
    snippet = json.loads((tmp_path / "schemas" / "vscode-settings.json").read_text(encoding="utf-8"))
    assert len(snippet["json.schemas"]) == len(schemas.schemas())
    for path in written:
        json.loads(path.read_text(encoding="utf-8"))
