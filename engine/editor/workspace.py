"""The editor's view of a content folder: packs, their files, checks and saves.

Everything here is plain Python with no web code, so it is easy to test.
Three rules protect the packs:

* Nothing is written that the loader has not seen first. A save copies the
  content folder to a temporary directory, puts the new files in, and loads
  the edited pack and every pack built on it. Only a pack that loads is
  written back, unless the author explicitly saves anyway.
* The previous version of a file is kept in ``~/.terminal_zone/editor_backups``
  before it is replaced, never inside the content folder or the repo. The
  very first version the editor ever replaced is kept for good.
* A file that changed on disk since the editor read it is never overwritten.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import save
from ..content import loader
from ..errors import ContentError
from ..paths import CONTENT_ROOT
from . import jsontext, refs

KEEP_BACKUPS = 30
ORIGINAL = "original"
_ID = re.compile(r"^[a-z0-9_]+$")
_BACKUP_NAME = re.compile(r"^[\w.-]+\.(original|\d{8}-\d{6}-\d{6})\.json$")

# The packs that come with the game. Editing them is allowed (git or the
# release zip still has the originals) but the page suggests a mod instead.
SHIPPED = ("hollow", "core", "dark_valley")

# What a new file for each section starts as.
SKELETONS = {
    "items": {"items": []},
    "jobs": {"jobs": []},
    "factions": {"factions": []},
    "entities": {"templates": []},
    "loot": {"tables": {}},
    "dialogue": {"dialogues": {}},
    "balance": {},
}


class WorkspaceError(Exception):
    """A request the editor refuses: a bad path, a stale file, a bad name."""


def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def _read(path: Path) -> str:
    # Bytes, not read_text: universal newlines would hide a file's CRLFs.
    return path.read_bytes().decode("utf-8")


def _write(path: Path, text: str) -> None:
    # newline="" writes exactly what is given; the default would turn every
    # LF into CRLF on Windows and rewrite the whole file.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")


def _load_json(path: Path) -> Any:
    try:
        return json.loads(_read(path))
    except (OSError, ValueError):
        return None


class Workspace:
    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()

    # --- finding things -------------------------------------------------------

    def pack_dir(self, pack: str) -> Path:
        """An editable pack: a folder with a manifest directly inside the root."""
        path = (self.root / pack).resolve()
        if path.parent != self.root or not (path / loader.MANIFEST).is_file():
            raise WorkspaceError(f"no pack named '{pack}' in {self.root}")
        return path

    def _locate(self, pack: str) -> Path | None:
        """Any pack the loader could use: in the root, else shipped with the game."""
        for base in (self.root, CONTENT_ROOT):
            path = base / pack
            if (path / loader.MANIFEST).is_file():
                return path
        return None

    def file_path(self, pack: str, rel: str) -> Path:
        base = self.pack_dir(pack)
        path = (base / rel).resolve()
        if base not in path.parents or path.suffix != ".json":
            raise WorkspaceError(f"'{rel}' is not a JSON file inside pack '{pack}'")
        return path

    def _manifest(self, pack_dir: Path) -> dict:
        data = _load_json(pack_dir / loader.MANIFEST)
        return data if isinstance(data, dict) else {}

    def packs(self) -> list[dict]:
        out = []
        for path in sorted(p for p in self.root.iterdir() if (p / loader.MANIFEST).is_file()):
            manifest = self._manifest(path)
            out.append({
                "id": path.name,
                "name": str(manifest.get("name") or path.name),
                "description": str(manifest.get("description") or ""),
                "requires": [str(r) for r in manifest.get("requires", []) if isinstance(r, str)],
                "shipped": path.name in SHIPPED and path.resolve() == (CONTENT_ROOT / path.name).resolve(),
                "dependents": self.dependents(path.name),
            })
        return out

    def _files_in(self, pack_dir: Path) -> list[dict]:
        files = self._manifest(pack_dir).get("files", {})
        out = [{"path": loader.MANIFEST, "section": "manifest"}]
        seen = {loader.MANIFEST}
        for section in loader.SECTIONS:
            patterns = files.get(section, []) if isinstance(files, dict) else []
            for pattern in patterns if isinstance(patterns, list) else []:
                for path in sorted(pack_dir.glob(str(pattern))):
                    rel = path.relative_to(pack_dir).as_posix()
                    if path.is_file() and rel not in seen:
                        seen.add(rel)
                        out.append({"path": rel, "section": section})
        return out

    def files(self, pack: str) -> list[dict]:
        """The manifest first, then every file it lists, section by section."""
        return self._files_in(self.pack_dir(pack))

    def section_of(self, pack: str, rel: str) -> str:
        for entry in self.files(pack):
            if entry["path"] == rel:
                return entry["section"]
        return "other"

    def chain(self, pack: str) -> list[str]:
        """The pack and everything it requires, dependencies first."""
        order: list[str] = []

        def visit(name: str) -> None:
            path = self._locate(name)
            if name in order or path is None:
                return
            order.append(name)  # placed now so a requires-loop can't recurse forever
            for dependency in self._manifest(path).get("requires", []):
                if isinstance(dependency, str):
                    visit(dependency)
            order.remove(name)
            order.append(name)

        visit(pack)
        return order

    def dependents(self, pack: str) -> list[str]:
        """Packs in the root that build on ``pack``, directly or not."""
        names = [p.name for p in self.root.iterdir() if (p / loader.MANIFEST).is_file()]
        return sorted(n for n in names if n != pack and pack in self.chain(n))

    # --- reading --------------------------------------------------------------

    def read(self, pack: str, rel: str) -> dict:
        path = self.file_path(pack, rel)
        text = _read(path)
        try:
            data = json.loads(text)
            error = ""
        except ValueError as exc:
            data, error = None, f"invalid JSON: {exc}"
        return {
            "pack": pack, "path": rel, "section": self.section_of(pack, rel),
            "data": data, "text": text, "error": error, "digest": _digest(text),
        }

    def ids(self, pack: str) -> dict[str, Any]:
        """Every id the pack can refer to, read from the raw JSON of its chain.

        Deliberately not from the loader: the index has to work while the pack
        is half-edited and does not load. ``owners`` says which packs define
        each id, so the page can mark the entries a mod overrides.
        """
        index: dict[str, Any] = {
            key: set() for key in (
                "items", "factions", "templates", "loot", "maps", "dialogues", "roles",
                "name_generators", "jobs", "categories", "tags",
            )
        }
        locations: dict[str, list[str]] = {}
        owners: dict[str, dict[str, list[str]]] = {}
        for name in self.chain(pack):
            pack_dir = self._locate(name)
            for entry in self._files_in(pack_dir):
                if entry["section"] == "manifest":
                    continue
                data = _load_json(pack_dir / entry["path"])
                if not isinstance(data, dict):
                    continue
                _collect(entry["section"], data, index, locations)
                for key in refs.RENAMEABLE & set(index):
                    for ident in _defined_here(entry["section"], data, key):
                        owners.setdefault(key, {}).setdefault(ident, [])
                        if name not in owners[key][ident]:
                            owners[key][ident].append(name)
        out: dict[str, Any] = {key: sorted(values) for key, values in index.items()}
        out["locations"] = {key: sorted(set(values)) for key, values in locations.items()}
        out["packs"] = [p.name for p in self.root.iterdir() if (p / loader.MANIFEST).is_file()]
        out["owners"] = owners
        out["chain"] = self.chain(pack)
        return out

    # --- checking and saving --------------------------------------------------

    def project(self, pack: str) -> dict:
        """The whole pack at once: every file of it, and (read-only) every file
        of the packs it builds on, so the page can show what a mod inherits."""
        files = []
        for entry in self.files(pack):
            opened = self.read(pack, entry["path"])
            files.append({key: opened[key] for key in ("path", "section", "data", "digest", "error")})
        base = []
        for name in self.chain(pack)[:-1]:
            pack_dir = self._locate(name)
            for entry in self._files_in(pack_dir):
                data = _load_json(pack_dir / entry["path"])
                if data is not None:
                    base.append({"pack": name, "path": entry["path"], "section": entry["section"], "data": data})
        info = next((p for p in self.packs() if p["id"] == pack), {})
        return {"pack": pack, "files": files, "base": base, "chain": self.chain(pack), "info": info}

    def _texts(self, pack: str, changes: dict[str, Any], digests: dict[str, str] | None,
               deleted: list[str] = ()) -> tuple[dict, dict]:
        """New text for each changed file, and what each held before (None if new).

        With ``digests`` (a save), a file that changed on disk since the page
        read it is refused, and so is a "new" file that already exists.
        """
        texts: dict[tuple[str, str], str] = {}
        originals: dict[tuple[str, str], str | None] = {}
        for rel, data in changes.items():
            path = self.file_path(pack, rel)
            if path.exists():
                original = self._guard(pack, rel, digests.get(rel, "")) if digests is not None else _read(path)
                if digests is not None and rel not in digests:
                    raise WorkspaceError(f"{pack}/{rel} already exists on disk; reload to see it")
                text = jsontext.update(original, data)
            else:
                original, text = None, jsontext.format_new(data)
            texts[(pack, rel)], originals[(pack, rel)] = text, original
        for rel in deleted:
            path = self.file_path(pack, rel)
            if path.exists():
                originals[(pack, rel)] = self._guard(pack, rel, digests.get(rel, "")) if digests is not None else _read(path)
        return texts, originals

    def check_many(self, pack: str, changes: dict[str, Any], deleted: list[str] = ()) -> dict:
        """Load the pack (and the packs built on it) as if ``changes`` were saved."""
        texts, originals = self._texts(pack, changes, None, deleted)
        result = self._check_texts(pack, texts, {(pack, rel) for rel in deleted})
        result["changed"] = sorted(rel for (_, rel), text in texts.items() if text != originals[(pack, rel)])
        return result

    def save_many(self, pack: str, changes: dict[str, Any], digests: dict[str, str],
                  force: bool = False, deleted: list[str] = ()) -> dict:
        """Write every changed file together if the pack loads (or ``force``).

        Each replaced file is backed up first; a file that changed on disk
        since the page read it stops the whole save.
        """
        texts, originals = self._texts(pack, changes, digests, deleted)
        result = self._check_texts(pack, texts, {(pack, rel) for rel in deleted})
        if not result["ok"] and not force:
            result["saved"] = False
            return result
        written = {}
        for (name, rel), text in texts.items():
            original = originals[(name, rel)]
            if text != original:
                if original is not None:
                    self._backup(name, rel, original)
                _write(self.file_path(name, rel), text)
            written[rel] = _digest(text)
        for rel in deleted:
            original = originals.get((pack, rel))
            if original is not None:
                self._backup(pack, rel, original)
                self.file_path(pack, rel).unlink()
        result.update(saved=True, digests=written, deleted=list(deleted),
                      changed=sorted(rel for (_, rel), t in texts.items() if t != originals[(pack, rel)]))
        return result

    def check(self, pack: str, rel: str, data: Any) -> dict:
        """Load the pack (and the packs built on it) as if ``data`` were saved."""
        result = self.check_many(pack, {rel: data})
        result["changed"] = bool(result["changed"])
        return result

    def _check_texts(self, pack: str, texts: dict[tuple[str, str], str],
                     removed: set[tuple[str, str]] = frozenset()) -> dict:
        """Load ``pack`` and its dependents with ``texts`` ({(pack, rel): text}) in place
        and the ``removed`` files gone."""
        affected = [pack] + self.dependents(pack)
        with tempfile.TemporaryDirectory(prefix="tz-editor-") as temp:
            # Same folder name, so error messages read exactly like --validate's.
            copy = Path(temp) / self.root.name
            shutil.copytree(self.root, copy, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".git"))
            for (name, rel), text in texts.items():
                _write(copy / name / rel, text)
            for name, rel in removed:
                (copy / name / rel).unlink(missing_ok=True)
            for name in affected:
                try:
                    content = loader.load(copy / name, root=copy)
                except ContentError as error:
                    return {
                        "ok": False, "pack": name, "error": str(error), "path": error.path,
                        "warnings": [], "affected": affected,
                    }
                if name == pack:
                    warnings = list(content.warnings)
                    summary = content.describe()
        return {"ok": True, "error": "", "warnings": warnings, "summary": summary, "affected": affected}

    def _guard(self, pack: str, rel: str, digest: str) -> str:
        """The file's text, if nobody changed it since the page read it."""
        original = _read(self.file_path(pack, rel))
        if digest and digest != _digest(original):
            raise WorkspaceError(
                f"{pack}/{rel} changed on disk since you opened it (in another program?). "
                "Reload it to see that version."
            )
        return original

    def save(self, pack: str, rel: str, data: Any, digest: str, force: bool = False) -> dict:
        """Write ``data`` back if it loads (or ``force``) and nobody else changed the file."""
        result = self.save_many(pack, {rel: data}, {rel: digest}, force)
        if result.get("saved"):
            result.update(changed=bool(result["changed"]), digest=result["digests"][rel])
        return result

    # --- backups --------------------------------------------------------------

    def backup_folder(self) -> Path:
        return save.home() / "editor_backups"

    def _backup_stem(self, rel: str) -> str:
        return rel.replace("/", "__").removesuffix(".json")

    def _backup(self, pack: str, rel: str, text: str) -> Path:
        folder = self.backup_folder() / pack
        folder.mkdir(parents=True, exist_ok=True)
        stem = self._backup_stem(rel)
        original = folder / f"{stem}.{ORIGINAL}.json"
        if not original.exists():
            # The first version the editor ever replaced: never pruned.
            _write(original, text)
        target = folder / f"{stem}.{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.json"
        _write(target, text)
        dated = sorted(p for p in folder.glob(f"{stem}.*.json") if not p.name.endswith(f".{ORIGINAL}.json"))
        for stale in dated[:-KEEP_BACKUPS]:
            stale.unlink(missing_ok=True)
        return target

    def backups(self, pack: str, rel: str) -> list[dict]:
        """A file's backups, newest first, the original last."""
        self.file_path(pack, rel)
        folder = self.backup_folder() / pack
        stem = self._backup_stem(rel)
        out = []
        for path in folder.glob(f"{stem}.*.json") if folder.is_dir() else []:
            stamp = path.name[len(stem) + 1:-len(".json")]
            if "." in stamp:
                continue  # another file whose name starts the same way
            if stamp == ORIGINAL:
                label, order = "the first version the editor replaced", ""
            else:
                when = datetime.strptime(stamp, "%Y%m%d-%H%M%S-%f")
                label, order = when.strftime("%Y-%m-%d %H:%M:%S"), stamp
            out.append({"name": path.name, "label": label, "order": order, "original": stamp == ORIGINAL})
        out.sort(key=lambda b: b["order"], reverse=True)
        return out

    def read_backup(self, pack: str, rel: str, name: str) -> Any:
        self.file_path(pack, rel)
        if not _BACKUP_NAME.match(name) or not name.startswith(self._backup_stem(rel) + "."):
            raise WorkspaceError("no such backup")
        path = self.backup_folder() / pack / name
        data = _load_json(path)
        if data is None:
            raise WorkspaceError("that backup can't be read")
        return data

    # --- references -----------------------------------------------------------

    def references(self, pack: str, collection: str, ident: str, scope: str = "") -> list[dict]:
        """Everywhere ``ident`` is used: the pack, the packs built on it, and
        the packs it builds on (``base``: an override there changes what they
        get, but renaming here leaves them alone)."""
        if collection not in refs.RENAMEABLE:
            return []
        bases = [name for name in reversed(self.chain(pack)) if name != pack]
        out = []
        for name in [pack] + self.dependents(pack) + bases:
            pack_dir = self._locate(name)
            if pack_dir is None:
                continue
            for entry in self._files_in(pack_dir):
                data = _load_json(pack_dir / entry["path"])
                for path in refs.find(entry["section"], data, collection, ident, scope):
                    out.append({
                        "pack": name, "path": entry["path"], "where": refs.describe(data, path),
                        "entry": refs.entry_of(data, path), "base": name in bases,
                    })
        return out

    def rename(self, pack: str, rel: str, data: Any, digest: str, collection: str,
               old: str, new: str, scope: str = "") -> dict:
        """Rename with one open file's unsaved data; see :meth:`rename_many`."""
        result = self.rename_many(pack, {rel: data}, {rel: digest}, collection, old, new, scope)
        if result.get("saved"):
            result.update(data=result["data"].get(rel, data), digest=result["digests"].get(rel, digest))
        return result

    def rename_many(self, pack: str, changes: dict[str, Any], digests: dict[str, str], collection: str,
                    old: str, new: str, scope: str = "") -> dict:
        """Rename an id and every reference to it, as one checked save.

        Covers the pack and every pack built on it, since they refer to its
        ids too. ``changes`` are the page's unsaved files ({rel: data}); they
        are renamed and saved along with the rest.
        """
        if collection not in refs.RENAMEABLE:
            raise WorkspaceError(f"{collection} can't be renamed")
        new = new.strip().lower()
        if not _ID.match(new):
            raise WorkspaceError("an id uses only a-z, 0-9 and _")
        ids = self.ids(pack)
        taken = ids["locations"].get(scope.lower(), []) if collection == "locations" else ids.get(collection, [])
        if new in taken or any(_defines(data, collection, new, scope) for data in changes.values()):
            raise WorkspaceError(f"'{new}' is already used; pick another id")
        texts: dict[tuple[str, str], str] = {}
        originals: dict[tuple[str, str], str | None] = {}
        renamed: dict[str, Any] = {}
        count = 0
        own = {e["path"]: e["section"] for e in self.files(pack)}
        for rel in changes:
            own.setdefault(rel, _section_guess(rel, changes[rel]))
        for name in [pack] + self.dependents(pack):
            sections = own if name == pack else {e["path"]: e["section"] for e in self.files(name)}
            for file_rel, section in sections.items():
                key = (name, file_rel)
                path = self.file_path(name, file_rel)
                if name == pack and file_rel in changes:
                    original = self._guard(pack, file_rel, digests.get(file_rel, "")) if path.exists() else None
                    current = json.loads(json.dumps(changes[file_rel]))
                else:
                    original = _read(path)
                    current = _load_json(path)
                if current is None:
                    continue
                count += refs.rename(section, current, collection, old, new, scope)
                text = jsontext.update(original, current) if original is not None else jsontext.format_new(current)
                if name == pack:
                    renamed[file_rel] = current
                if text != original:
                    texts[key], originals[key] = text, original
        if not count:
            raise WorkspaceError(f"'{old}' isn't defined or used in this pack")
        result = self._check_texts(pack, texts)
        if not result["ok"]:
            result.update(saved=False)
            return result
        written = {}
        for (name, file_rel), text in texts.items():
            if originals[(name, file_rel)] is not None:
                self._backup(name, file_rel, originals[(name, file_rel)])
            _write(self.file_path(name, file_rel), text)
            if name == pack:
                written[file_rel] = _digest(text)
        result.update(
            saved=True, count=count, digests=written,
            data={rel: renamed[rel] for rel in changes if rel in renamed},
            files=[f"{name}/{file_rel}" for name, file_rel in sorted(texts)],
        )
        return result

    # --- building on another pack ---------------------------------------------

    def inherited(self, pack: str, section: str) -> list[dict]:
        """Entries the packs this one builds on define for ``section``.

        A mod overrides one by defining an entry with the same id, so these are
        what the editor shows greyed with an Override button. Later packs in the chain win, as in the loader.
        """
        found: dict[tuple, dict] = {}
        for name in self.chain(pack)[:-1]:
            pack_dir = self._locate(name)
            for entry in self._files_in(pack_dir):
                if entry["section"] != section or section == "maps":
                    continue
                data = _load_json(pack_dir / entry["path"])
                if not isinstance(data, dict):
                    continue
                for key, value in data.items():
                    if isinstance(value, list) and value and all(isinstance(e, dict) and "id" in e for e in value):
                        for item in value:
                            found[(key, "list", str(item["id"]))] = _candidate(name, key, "list", str(item["id"]), item)
                    elif isinstance(value, dict) and value and all(isinstance(v, dict) for v in value.values()):
                        for sub, item in value.items():
                            found[(key, "dict", sub)] = _candidate(name, key, "dict", sub, item)
                    elif isinstance(value, dict):
                        found[("", "section", key)] = _candidate(name, "", "section", key, value)
        return sorted(found.values(), key=lambda c: (c["group"], c["key"]))

    def _add_to_manifest(self, pack: str, section: str, rel: str) -> None:
        base = self.pack_dir(pack)
        manifest_path = base / loader.MANIFEST
        text = _read(manifest_path)
        manifest = json.loads(text)
        patterns = manifest.setdefault("files", {}).setdefault(section, [])
        if any((base / rel) in base.glob(p) for p in patterns):
            return
        patterns.append(rel)
        self._backup(pack, loader.MANIFEST, text)
        _write(manifest_path, jsontext.update(text, manifest))

    def new_file(self, pack: str, section: str) -> str:
        """Start a file for a section the pack doesn't have yet."""
        if section not in SKELETONS:
            raise WorkspaceError(f"can't start a '{section}' file here; maps are added with New map")
        rel = f"{section}.json"
        target = self.pack_dir(pack) / rel
        if target.exists():
            raise WorkspaceError(f"{pack}/{rel} already exists")
        _write(target, jsontext.format_new(SKELETONS[section]))
        self._add_to_manifest(pack, section, rel)
        return rel

    def new_map(self, pack: str, map_id: str, name: str, copy_from: str = "") -> str:
        """Add a map file to a pack: an empty one, or a copy of a map it builds on.

        A copied map has the same id, so in this pack it replaces the original.
        """
        map_id = map_id.strip().lower()
        if not _ID.match(map_id):
            raise WorkspaceError("a map id uses only a-z, 0-9 and _")
        base = self.pack_dir(pack)
        rel = f"maps/{map_id}.json"
        target = base / rel
        if target.exists():
            raise WorkspaceError(f"{pack}/{rel} already exists")
        own_maps = {
            _norm_id(_load_json(base / e["path"])) for e in self.files(pack) if e["section"] == "maps"
        }
        if map_id in own_maps:
            raise WorkspaceError(f"this pack already has a map called '{map_id}'")
        if copy_from:
            source = self._find_map(copy_from, map_id)
            if source is None:
                raise WorkspaceError(f"pack '{copy_from}' has no map called '{map_id}'")
            _write(target, _read(source))
        else:
            if map_id in self.ids(pack)["maps"]:
                raise WorkspaceError(
                    f"a map called '{map_id}' already exists in a pack this one builds on; "
                    "copy it to change it, or pick another id"
                )
            _write(target, jsontext.format_new({
                "id": map_id,
                "name": name.strip() or map_id.replace("_", " ").title(),
                "description": "Describe this map.",
                "population": {"quotas": {}, "spawn_tags": []},
                "ambient_spawns": [],
                "locations": [{
                    "id": "start", "pos": [0, 0], "name": "First Place",
                    "description": "Describe this place.", "tags": [], "links": [],
                }],
            }))
        self._add_to_manifest(pack, "maps", rel)
        return rel

    def _find_map(self, pack: str, map_id: str) -> Path | None:
        pack_dir = self._locate(pack)
        if pack_dir is None:
            return None
        for entry in self._files_in(pack_dir):
            if entry["section"] == "maps" and _norm_id(_load_json(pack_dir / entry["path"])) == map_id:
                return pack_dir / entry["path"]
        return None

    def base_maps(self, pack: str) -> list[dict]:
        """Maps from the packs this one builds on, for "copy a map"."""
        out = {}
        for name in self.chain(pack)[:-1]:
            pack_dir = self._locate(name)
            for entry in self._files_in(pack_dir):
                if entry["section"] == "maps":
                    data = _load_json(pack_dir / entry["path"])
                    map_id = _norm_id(data)
                    if map_id:
                        out[map_id] = {"pack": name, "id": map_id, "name": str((data or {}).get("name") or map_id)}
        return sorted(out.values(), key=lambda m: m["id"])

    def new_pack(self, name: str, base: str) -> str:
        from ..scaffold import create_pack

        folder = re.sub(r"[^a-z0-9_]", "_", name.strip().lower()).strip("_")
        if not folder:
            raise WorkspaceError("give the pack a name")
        if (self.root / folder).exists():
            raise WorkspaceError(f"{self.root / folder} already exists")
        try:
            create_pack(self.root / folder, self.pack_dir(base))
        except ContentError as error:
            shutil.rmtree(self.root / folder, ignore_errors=True)
            raise WorkspaceError(str(error)) from error
        return folder

    def new_world(self, spec: dict) -> str:
        """Create a pack from the New world wizard's answers (see newworld.py)."""
        from . import newworld

        try:
            return newworld.create(self.root, spec, self.root)
        except newworld.WizardError as error:
            raise WorkspaceError(str(error)) from error

    def new_world_options(self) -> dict:
        """Per pack: its factions, start, items and places, for the wizard's choices."""
        from . import newworld

        return newworld.options(self.root, self.root)


def _section_guess(rel: str, data: Any) -> str:
    """The section of a file the page made but hasn't saved yet."""
    if rel.startswith("maps/"):
        return "maps"
    stem = rel.removesuffix(".json")
    return stem if stem in loader.SECTIONS else "other"


def _defines(data: Any, collection: str, ident: str, scope: str) -> bool:
    """Whether unsaved ``data`` already defines ``ident`` (so a rename would clash)."""
    if not isinstance(data, dict):
        return False
    if collection == "locations":
        return _norm_id(data) == scope.lower() and any(
            isinstance(e, dict) and str(e.get("id", "")).lower() == ident for e in data.get("locations", []) or []
        )
    for section in refs.DEFINES:
        if ident in _defined_here(section, data, collection):
            return True
    return False


def _norm_id(data: Any) -> str:
    return data["id"].strip().lower() if isinstance(data, dict) and isinstance(data.get("id"), str) else ""


def _candidate(pack: str, group: str, kind: str, key: str, value: Any) -> dict:
    label = ""
    if isinstance(value, dict):
        label = str(value.get("name") or value.get("title") or "")
    return {"pack": pack, "group": group, "kind": kind, "key": key, "label": label, "value": value}


def _defined_here(section: str, data: dict, collection: str) -> set[str]:
    out = set()
    for key, defined in refs.DEFINES.get(section, {}).items():
        if defined != collection:
            continue
        group = data.get(key)
        if isinstance(group, list):
            out |= {str(e["id"]).lower() for e in group if isinstance(e, dict) and "id" in e}
        elif isinstance(group, dict):
            out |= {str(k).lower() for k in group}
    if collection == "maps" and section == "maps":
        out |= {_norm_id(data)} - {""}
    return out


def _collect(section: str, data: dict, index: dict[str, set], locations: dict[str, list]) -> None:
    def ids_of(entries) -> list[str]:
        if isinstance(entries, dict):
            return [str(k).lower() for k in entries]
        if isinstance(entries, list):
            return [str(e["id"]).lower() for e in entries if isinstance(e, dict) and "id" in e]
        return []

    if section == "items":
        for entry in data.get("items", []) if isinstance(data.get("items"), list) else []:
            if isinstance(entry, dict):
                if "id" in entry:
                    index["items"].add(str(entry["id"]).lower())
                if isinstance(entry.get("category"), str):
                    index["categories"].add(entry["category"].lower())
    elif section == "factions":
        index["factions"].update(ids_of(data.get("factions")))
    elif section == "entities":
        index["templates"].update(ids_of(data.get("templates")))
        index["roles"].update(ids_of(data.get("roles")))
        index["name_generators"].update(ids_of(data.get("name_generators")))
        for entry in data.get("templates", []) if isinstance(data.get("templates"), list) else []:
            if isinstance(entry, dict):
                index["tags"].update(str(t).lower() for t in entry.get("tags", []) if isinstance(t, str))
    elif section == "loot":
        index["loot"].update(ids_of(data.get("tables")))
    elif section == "dialogue":
        index["dialogues"].update(ids_of(data.get("dialogues")))
    elif section == "jobs":
        index["jobs"].update(ids_of(data.get("jobs")))
    elif section == "maps" and isinstance(data.get("id"), str):
        map_id = data["id"].lower()
        index["maps"].add(map_id)
        nodes = data.get("locations", [])
        locations.setdefault(map_id, []).extend(ids_of(nodes))
        for entry in nodes if isinstance(nodes, list) else []:
            if isinstance(entry, dict):
                index["tags"].update(str(t).lower() for t in entry.get("tags", []) if isinstance(t, str))
