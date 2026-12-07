"""The content editor: format-preserving saves, checks, the server, live runs.

Every test works on a copy of content/, never the shipped packs.
"""
from __future__ import annotations

import copy
import json
import random
import shutil
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from engine import save
from engine.content import loader
from engine.editor import jsontext, workspace
from engine.editor.live import LiveManager
from engine.editor.server import make_server
from engine.editor.workspace import Workspace, WorkspaceError
from engine.paths import CONTENT_ROOT

from .conftest import CONTENT

SHIPPED_FILES = sorted(CONTENT.rglob("*.json"))


def _raw(path):
    # Exact text, CRLFs included; read_text would quietly turn them into LFs.
    return path.read_bytes().decode("utf-8")


@pytest.fixture
def root(tmp_path):
    target = tmp_path / "content"
    shutil.copytree(CONTENT, target)
    return target


@pytest.fixture
def ws(root):
    return Workspace(root)


# --- jsontext -----------------------------------------------------------------

@pytest.mark.parametrize("path", SHIPPED_FILES, ids=lambda p: p.relative_to(CONTENT).as_posix())
def test_unchanged_data_writes_the_file_back_byte_for_byte(path):
    text = path.read_bytes().decode("utf-8")
    assert jsontext.update(text, json.loads(text)) == text


def test_one_edit_changes_one_line():
    text = _raw(CONTENT / "core" / "items.json")
    data = json.loads(text)
    data["items"][0]["value"] = 99
    out = jsontext.update(text, data)
    changed = [(a, b) for a, b in zip(text.splitlines(), out.splitlines()) if a != b]
    assert len(text.splitlines()) == len(out.splitlines())
    assert changed == [('      "weight": 1.5, "value": 10,', '      "weight": 1.5, "value": 99,')]


def test_new_entries_follow_their_neighbours_style():
    text = '{\n  "factions": [\n    {"id": "a", "name": "A"},\n    {"id": "b", "name": "B"}\n  ]\n}\n'
    data = json.loads(text)
    data["factions"].append({"id": "c", "name": "C"})
    assert jsontext.update(text, data) == (
        '{\n  "factions": [\n    {"id": "a", "name": "A"},\n    {"id": "b", "name": "B"},\n'
        '    {"id": "c", "name": "C"}\n  ]\n}\n'
    )


def test_crlf_files_stay_crlf():
    text = '{\r\n  "a": 1,\r\n  "b": [1, 2]\r\n}\r\n'
    out = jsontext.update(text, {"a": 2, "b": [1, 2], "c": {"x": True}})
    assert json.loads(out) == {"a": 2, "b": [1, 2], "c": {"x": True}}
    assert "\n" not in out.replace("\r\n", "")


def test_a_float_sent_back_as_an_int_is_not_an_edit():
    # JavaScript has one number type: 5.0 comes back from the page as 5.
    text = '{"amount": 5.0, "flag": true}'
    assert jsontext.update(text, {"amount": 5, "flag": True}) == text
    assert jsontext.update(text, {"amount": 5, "flag": 1}) != text


def _mutate(value, rng, depth=0):
    if isinstance(value, dict) and value:
        key = rng.choice(list(value))
        roll = rng.random()
        if roll < 0.2:
            del value[key]
        elif roll < 0.35:
            value[f"new_{depth}"] = {"a": [1, 2], "b": "text"}
        elif isinstance(value[key], (dict, list)) and value[key]:
            _mutate(value[key], rng, depth + 1)
        else:
            value[key] = rng.choice([1, 2.5, "s", False, [1], {"q": 1}])
    elif isinstance(value, list) and value:
        index = rng.randrange(len(value))
        roll = rng.random()
        if roll < 0.2:
            value.pop(index)
        elif roll < 0.35:
            value.insert(index, copy.deepcopy(value[index]))
        elif isinstance(value[index], (dict, list)) and value[index]:
            _mutate(value[index], rng, depth + 1)
        else:
            value[index] = 7


@pytest.mark.parametrize("path", SHIPPED_FILES[::3], ids=lambda p: p.relative_to(CONTENT).as_posix())
def test_any_edit_round_trips(path):
    text = _raw(path)
    original = json.loads(text)
    rng = random.Random(path.name)
    for _ in range(25):
        data = copy.deepcopy(original)
        for _ in range(rng.randint(1, 4)):
            _mutate(data, rng)
        assert json.loads(jsontext.update(text, data)) == data


# --- workspace ----------------------------------------------------------------

def test_packs_and_files_come_from_the_manifests(ws):
    assert {p["id"] for p in ws.packs()} >= {"core", "hollow", "dark_valley"}
    files = ws.files("core")
    assert files[0] == {"path": "manifest.json", "section": "manifest"}
    assert {"path": "maps/cordon.json", "section": "maps"} in files


def test_paths_outside_a_pack_are_refused(ws):
    for pack, rel in [("hollow", "../core/items.json"), ("hollow", "manifest.txt"), ("..", "x.json"), ("nope", "a.json")]:
        with pytest.raises(WorkspaceError):
            ws.file_path(pack, rel)


def test_check_uses_the_real_loader_and_writes_nothing(ws, root):
    before = (root / "hollow" / "items.json").read_bytes()
    data = ws.read("hollow", "items.json")["data"]
    assert ws.check("hollow", "items.json", data)["ok"]
    data["items"][0]["id"] = "renamed_away"
    result = ws.check("hollow", "items.json", data)
    assert not result["ok"]
    assert "unknown item" in result["error"]
    assert (root / "hollow" / "items.json").read_bytes() == before


def test_check_covers_packs_built_on_the_edited_one(ws):
    data = ws.read("core", "items.json")["data"]
    assert "dark_valley" in ws.check("core", "items.json", data)["affected"]


def test_save_refuses_a_broken_pack_unless_forced(ws, root):
    opened = ws.read("hollow", "items.json")
    data = opened["data"]
    data["items"][0]["id"] = "renamed_away"
    result = ws.save("hollow", "items.json", data, opened["digest"])
    assert not result["saved"]
    assert _raw(root / "hollow" / "items.json") == opened["text"]
    forced = ws.save("hollow", "items.json", data, opened["digest"], force=True)
    assert forced["saved"] and not forced["ok"]


def test_save_writes_backs_up_and_detects_outside_changes(ws, root):
    opened = ws.read("hollow", "items.json")
    data = opened["data"]
    data["items"][0]["value"] = 12345
    result = ws.save("hollow", "items.json", data, opened["digest"])
    assert result["saved"] and result["changed"]
    assert "12345" in (root / "hollow" / "items.json").read_text(encoding="utf-8")
    backups = list((save.home() / "editor_backups" / "hollow").glob("items.*.json"))
    assert any(_raw(b) == opened["text"] for b in backups)
    # A second save from the stale copy would overwrite the first one.
    with pytest.raises(WorkspaceError, match="changed on disk"):
        ws.save("hollow", "items.json", data, opened["digest"])


def test_new_map_loads_and_lands_in_the_index(ws, root):
    rel = ws.new_map("hollow", "old_quarry", "Old Quarry")
    assert (root / "hollow" / rel).is_file()
    assert "old_quarry" in ws.ids("hollow")["maps"]
    data = ws.read("hollow", rel)["data"]
    assert ws.check("hollow", rel, data)["ok"]
    with pytest.raises(WorkspaceError):
        ws.new_map("hollow", "old_quarry", "")
    with pytest.raises(WorkspaceError):
        ws.new_map("hollow", "../escape", "")


def test_new_map_is_added_to_a_manifest_that_lists_files_by_name(ws, root):
    path = root / "core" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["files"]["maps"] = ["maps/cordon.json", "maps/garbage.json"]
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rel = ws.new_map("core", "quarry", "")
    assert rel in json.loads((root / "core" / "manifest.json").read_text(encoding="utf-8"))["files"]["maps"]


def test_new_pack_is_a_working_mod(ws):
    pack = ws.new_pack("My Test Mod", "hollow")
    assert pack == "my_test_mod"
    assert ws.check(pack, "items.json", ws.read(pack, "items.json")["data"])["ok"]


# --- new world wizard ----------------------------------------------------------

def _wizard_spec(kind, base, **extra):
    spec = {
        "name": "Ash Reach", "kind": kind, "base": base,
        "factions": [{"name": "Wardens", "color": "cyan", "playable": True}, {"name": "Raiders", "color": "red"}],
        "player_faction": "wardens", "relations": {"wardens|raiders": -1},
        "region": {"name": "Ash Fields", "layout": "loop", "places": [
            {"name": "Gate"}, {"name": "Camp", "shelter": True, "start": True}, {"name": "Mill"}, {"name": "Ford"}]},
        "start": {"money": 222},
        "start_here": True,
    }
    spec.update(extra)
    return spec


@pytest.mark.parametrize("base", ["hollow", "core"])
@pytest.mark.parametrize("kind", ["mod", "standalone"])
def test_wizard_worlds_load_and_play(ws, root, kind, base):
    from engine.ui.game import Game

    pack = ws.new_world(_wizard_spec(kind, base))
    assert pack == "ash_reach"
    content = loader.load(root / pack, root=root)
    assert not content.warnings
    assert (content.start.map_id, content.start.location_id) == ("ash_fields", "camp")
    assert content.start.faction == "wardens" and content.start.money == 222
    assert content.factions.is_hostile("wardens", "raiders")
    assert "ash_reach_trader" in content.templates and "ash_reach_first_job" in content.jobs
    manifest = json.loads((root / pack / "manifest.json").read_text(encoding="utf-8"))
    assert ("requires" in manifest) == (kind == "mod")
    game = Game.headless(content, seed=3)
    for _ in range(25):
        game.advance()


def test_wizard_mod_joins_the_base_world_and_can_keep_its_start(ws, root):
    pack = ws.new_world(_wizard_spec("mod", "hollow", start_here=False, factions=[], starter=False,
                                     connect={"map": "saltmarsh", "location": "heron_tower"}))
    content = loader.load(root / pack, root=root)
    assert (content.start.map_id, content.start.location_id) == ("fenline", "lowgate")
    gate = content.maps["ash_fields"].locations["gate"]
    assert (gate.transition.map_id, gate.transition.entry) == ("saltmarsh", "heron_tower")
    assert not (root / pack / "factions.json").exists() and not (root / pack / "jobs.json").exists()


def test_wizard_refuses_a_taken_id_and_an_unknown_base(ws):
    with pytest.raises(WorkspaceError, match="already exists"):
        ws.new_world(_wizard_spec("mod", "hollow", name="Hollow"))
    with pytest.raises(WorkspaceError, match="pick a pack"):
        ws.new_world(_wizard_spec("mod", "nowhere"))


def test_wizard_options_describe_each_pack(ws):
    options = ws.new_world_options()
    assert {"hollow", "core"} <= set(options)
    hollow = options["hollow"]
    assert hollow["start"]["map"] == "fenline"
    assert any(f["id"] == "runner" for f in hollow["factions"])
    assert any(p["id"] == "lowgate" for p in hollow["places"])


def test_ids_survive_a_half_edited_pack(ws, root):
    (root / "hollow" / "jobs.json").write_text("{ not json", encoding="utf-8")
    ids = ws.ids("hollow")
    assert "pistol_ammo" in ids["items"]
    assert "lowgate" in ids["locations"]["fenline"]


# --- references and rename ----------------------------------------------------

RENAME_COLLECTIONS = ["items", "jobs", "factions", "templates", "roles", "name_generators", "loot", "dialogues", "maps"]


@pytest.mark.parametrize("collection", RENAME_COLLECTIONS)
def test_renaming_an_id_updates_every_reference_and_still_loads(ws, root, collection):
    ids = ws.ids("hollow")
    # Pick the id with the most references, so the rename has real work to do.
    old = max(ids["owners"][collection], key=lambda i: len(ws.references("hollow", collection, i)))
    used = ws.references("hollow", collection, old)
    opened = ws.read("hollow", "items.json")
    result = ws.rename("hollow", "items.json", opened["data"], opened["digest"], collection, old, "zz_renamed")
    assert result["saved"], result.get("error")
    assert result["count"] >= len(used)
    assert ws.references("hollow", collection, old) == []
    assert len(ws.references("hollow", collection, "zz_renamed")) == len(used)
    assert loader.load(root / "hollow", root=root)


def test_renaming_a_place_is_scoped_to_its_map(ws, root):
    used = ws.references("hollow", "locations", "east_road", "ashwood")
    assert any(r["path"] == "maps/hollowtown.json" for r in used)  # a gate from another map
    opened = ws.read("hollow", "maps/ashwood.json")
    result = ws.rename("hollow", "maps/ashwood.json", opened["data"], opened["digest"],
                       "locations", "east_road", "east_track", "ashwood")
    assert result["saved"], result.get("error")
    assert any(loc["id"] == "east_track" for loc in result["data"]["locations"])
    assert "east_track" in _raw(root / "hollow" / "maps" / "hollowtown.json")
    assert loader.load(root / "hollow", root=root)


def test_renaming_reaches_the_packs_built_on_this_one(ws, root):
    dv_text = "".join(_raw(p) for p in (root / "dark_valley").rglob("*.json"))
    old = next(i for i in ws.ids("core")["owners"]["items"] if f'"{i}"' in dv_text)
    opened = ws.read("core", "manifest.json")
    result = ws.rename("core", "manifest.json", opened["data"], opened["digest"], "items", old, "zz_core_item")
    assert result["saved"], result.get("error")
    assert any(f.startswith("dark_valley/") for f in result["files"])
    assert loader.load(root / "dark_valley", root=root)


def test_rename_refuses_bad_or_taken_ids_and_changes_nothing(ws, root):
    before = _raw(root / "hollow" / "items.json")
    opened = ws.read("hollow", "items.json")
    for new in ["Bad Id!", "shells"]:
        with pytest.raises(WorkspaceError):
            ws.rename("hollow", "items.json", opened["data"], opened["digest"], "items", "pistol_ammo", new)
    with pytest.raises(WorkspaceError):
        ws.rename("hollow", "items.json", opened["data"], opened["digest"], "items", "no_such_item", "fine_id")
    assert _raw(root / "hollow" / "items.json") == before


def test_references_in_a_mod_include_the_pack_it_builds_on(ws):
    mod = ws.new_pack("Ref Mod", "hollow")
    used = ws.references(mod, "items", "pistol_ammo")
    assert used and all(r["base"] and r["pack"] == "hollow" for r in used)
    assert all(r["where"] and r["entry"] for r in used)


# --- building on another pack -------------------------------------------------

def test_copying_an_entry_from_the_base_overrides_it(ws, root):
    mod = ws.new_pack("Copy Mod", "hollow")
    offered = ws.inherited(mod, "items")
    gun = next(c for c in offered if c["key"] == "coach_gun")
    assert gun["pack"] == "hollow" and gun["kind"] == "list" and gun["value"]["id"] == "coach_gun"
    opened = ws.read(mod, "items.json")
    data = opened["data"]
    value = copy.deepcopy(gun["value"])
    value["value"] = 1
    data["items"].append(value)
    assert ws.save(mod, "items.json", data, opened["digest"])["saved"]
    assert ws.ids(mod)["owners"]["items"]["coach_gun"] == ["hollow", mod]
    content = loader.load(root / mod, root=root)
    assert content.items["coach_gun"].value == 1


def test_new_file_starts_a_section_that_loads(ws, root):
    mod = ws.new_pack("File Mod", "hollow")
    have = {f["section"] for f in ws.files(mod)}
    missing = [s for s in workspace.SKELETONS if s not in have]
    assert missing
    for section in missing:
        rel = ws.new_file(mod, section)
        assert any(f["path"] == rel for f in ws.files(mod))
        assert ws.check(mod, rel, ws.read(mod, rel)["data"])["ok"]
        with pytest.raises(WorkspaceError):
            ws.new_file(mod, section)
    with pytest.raises(WorkspaceError):
        ws.new_file(mod, "maps")


def test_a_base_map_can_be_copied_but_not_shadowed_by_accident(ws, root):
    mod = ws.new_pack("Map Mod", "hollow")
    assert any(m["id"] == "ashwood" and m["pack"] == "hollow" for m in ws.base_maps(mod))
    with pytest.raises(WorkspaceError, match="copy it"):
        ws.new_map(mod, "ashwood", "")
    rel = ws.new_map(mod, "ashwood", "", copy_from="hollow")
    assert _raw(root / mod / rel) == _raw(root / "hollow" / "maps" / "ashwood.json")
    assert ws.check(mod, rel, ws.read(mod, rel)["data"])["ok"]
    with pytest.raises(WorkspaceError):
        ws.new_map(mod, "ashwood", "", copy_from="hollow")


def test_only_the_real_shipped_packs_are_flagged(ws):
    assert not any(p["shipped"] for p in ws.packs())
    real = {p["id"]: p for p in Workspace(CONTENT_ROOT).packs()}
    assert real["hollow"]["shipped"] and real["core"]["dependents"] == ["dark_valley"]


# --- backups ------------------------------------------------------------------

def test_backups_keep_the_original_forever_and_never_collide(ws, root, tmp_path, monkeypatch):
    monkeypatch.setenv("TZ_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(workspace, "KEEP_BACKUPS", 2)
    first = _raw(root / "hollow" / "items.json")
    for n in range(4):
        opened = ws.read("hollow", "items.json")
        opened["data"]["items"][0]["value"] = 1000 + n
        assert ws.save("hollow", "items.json", opened["data"], opened["digest"])["saved"]
    backups = ws.backups("hollow", "items.json")
    assert [b["original"] for b in backups] == [False, False, True]
    assert ws.read_backup("hollow", "items.json", backups[-1]["name"]) == json.loads(first)
    assert ws.read_backup("hollow", "items.json", backups[0]["name"])["items"][0]["value"] == 1002


def test_read_backup_only_opens_that_files_backups(ws, root, tmp_path, monkeypatch):
    monkeypatch.setenv("TZ_HOME", str(tmp_path / "home"))
    opened = ws.read("hollow", "items.json")
    opened["data"]["items"][0]["value"] = 4242
    ws.save("hollow", "items.json", opened["data"], opened["digest"])
    name = ws.backups("hollow", "items.json")[0]["name"]
    for bad in ["../items.original.json", "..\\x.original.json", name.replace("items", "loot"), "items.json"]:
        with pytest.raises(WorkspaceError):
            ws.read_backup("hollow", "items.json", bad)
    with pytest.raises(WorkspaceError):
        ws.read_backup("hollow", "loot.json", name)


# --- server -------------------------------------------------------------------

@pytest.fixture
def server(root):
    srv = make_server(root, "hollow", port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _call(srv, route, body=None, token=True, host=None):
    request = urllib.request.Request(srv.url + route, data=json.dumps(body).encode() if body is not None else None)
    if token:
        request.add_header("X-TZ-Token", srv.token)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if host:
        request.add_header("Host", host)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status, response.read().decode("utf-8")


def test_page_carries_the_token(server):
    status, page = _call(server, "", token=False)
    assert status == 200 and server.token in page
    status, script = _call(server, "static/js/core/api.js", token=False)
    assert status == 200 and "X-TZ-Token" in script
    request = urllib.request.Request(server.url + "static/js/app.js")
    with urllib.request.urlopen(request, timeout=30) as response:
        assert "javascript" in response.headers["Content-Type"]


def test_api_needs_the_token_and_a_local_host(server):
    with pytest.raises(urllib.error.HTTPError) as error:
        _call(server, "api/state", token=False)
    assert error.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as error:
        _call(server, "api/state", host="evil.example:80")
    assert error.value.code == 403
    with pytest.raises(urllib.error.HTTPError) as error:
        _call(server, "static/../workspace.py", token=False)
    assert error.value.code == 404


def test_api_round_trip(server, root):
    _, body = _call(server, "api/state")
    state = json.loads(body)
    assert state["defaultPack"] == "hollow" and state["catalog"]["kinds"]["job"]
    _, body = _call(server, "api/file?pack=hollow&path=items.json")
    opened = json.loads(body)
    opened["data"]["items"][1]["value"] = 777
    _, body = _call(server, "api/save", {"pack": "hollow", "path": "items.json", "data": opened["data"], "digest": opened["digest"]})
    assert json.loads(body)["saved"]
    assert "777" in (root / "hollow" / "items.json").read_text(encoding="utf-8")


def test_api_new_world(server, root):
    status, body = _call(server, "api/new-world-options")
    assert status == 200 and "hollow" in json.loads(body)["packs"]
    status, body = _call(server, "api/new-world", {"spec": _wizard_spec("mod", "core")})
    out = json.loads(body)
    assert out["pack"] == "ash_reach" and any(p["id"] == "ash_reach" for p in out["packs"])
    with pytest.raises(urllib.error.HTTPError) as error:
        _call(server, "api/new-world", {"spec": _wizard_spec("mod", "core")})
    assert error.value.code == 409  # the id is taken now


def test_live_run_through_the_api(server):
    _, body = _call(server, "api/live/start", {"pack": "hollow", "seed": 3})
    screen = json.loads(body)
    assert screen["running"] and "<span" in screen["html"]
    _, body = _call(server, "api/live/command", {"text": "look"})
    assert json.loads(body)["running"]


def test_api_rename_refs_and_history(server, root):
    _, body = _call(server, "api/refs?pack=hollow&collection=items&id=shells")
    assert json.loads(body)["refs"]
    _, body = _call(server, "api/file?pack=hollow&path=items.json")
    opened = json.loads(body)
    _, body = _call(server, "api/rename", {
        "pack": "hollow", "path": "items.json", "data": opened["data"], "digest": opened["digest"],
        "collection": "items", "old": "shells", "new": "buckshot",
    })
    result = json.loads(body)
    assert result["saved"] and result["count"] > 1
    _, body = _call(server, "api/backups?pack=hollow&path=items.json")
    name = json.loads(body)["backups"][0]["name"]
    _, body = _call(server, "api/backup?" + urllib.parse.urlencode({"pack": "hollow", "path": "items.json", "name": name}))
    assert any(i["id"] == "shells" for i in json.loads(body)["data"]["items"])
    _, body = _call(server, "api/inherited?pack=dark_valley&section=items")
    assert json.loads(body)["entries"]


def test_api_reports_bad_requests_and_keeps_serving_after_a_crash(server, monkeypatch, capsys):
    with pytest.raises(urllib.error.HTTPError) as error:
        _call(server, "api/file?pack=hollow")
    assert error.value.code == 400
    monkeypatch.setattr(server.workspace, "packs", lambda: 1 / 0)
    with pytest.raises(urllib.error.HTTPError) as error:
        _call(server, "api/state")
    assert error.value.code == 500
    monkeypatch.undo()
    assert _call(server, "api/ids?pack=hollow")[0] == 200


# --- live ---------------------------------------------------------------------

def test_live_runs_never_touch_the_save_list(root):
    live = LiveManager(root)
    before = save.list_saves(("hollow",))
    screen = live.start(root / "hollow", seed=1)
    assert screen["running"]
    for command in ["look", "rest", "save", "save mine", "wait 3"]:
        screen = live.command(command)
    assert "test run" in screen["html"]
    assert save.list_saves(("hollow",)) == before


def test_live_run_can_start_anywhere(root):
    live = LiveManager(root)
    screen = live.start(root / "hollow", seed=1, start=("deep", "cable_gallery"))
    assert screen["location"] == "deep:cable_gallery"
    assert "error" in live.start(root / "hollow", start=("deep", "nowhere"))


def test_live_world_snapshot_shows_the_whole_simulation(root):
    live = LiveManager(root)
    assert "error" in live.world()
    live.start(root / "hollow", seed=4)
    world = live.world()
    assert world["turn"] == 0 and world["running"]
    assert world["region"]["id"] == world["player"]["map"]
    places = {p["id"]: p for p in world["region"]["places"]}
    assert world["player"]["place"] in places
    assert all(n["place"] in places for n in world["npcs"])
    assert sum(r["npcs"] for r in world["regions"]) == world["population"]["total"]
    assert sum(world["population"]["factions"].values()) == world["population"]["total"]
    other = next(r["id"] for r in world["regions"] if r["id"] != world["player"]["map"])
    assert live.world(other)["region"]["id"] == other
    npc = world["npcs"][0]
    detail = live.npc(npc["uid"])
    assert detail["name"] == npc["name"] and "inventory" in detail and "standing" in detail
    assert "error" in live.npc(-1)


def test_live_test_controls(root):
    live = LiveManager(root)
    assert "error" in live.debug("heal", {})
    live.start(root / "hollow", seed=4)
    out = live.debug("skip", {"turns": 25})
    assert out["message"] == "25 turns passed." and live.world()["turn"] == 25
    assert live.world()["events"]  # the world got on with its life
    out = live.debug("teleport", {"map": "deep", "place": "cable_gallery"})
    assert out["location"] == "deep:cable_gallery" and "[editor]" in out["html"]
    before = live.world()["population"]["total"]
    out = live.debug("spawn", {"map": "deep", "place": "cable_gallery", "template": next(iter(live.run.game.engine.content.templates)), "count": 2})
    assert "Spawned 2" in out["message"] and live.world()["population"]["total"] == before + 2
    assert "Gave you 3" in live.debug("give", {"item": "shells", "count": 3})["message"]
    live.run.game.player.health = 1
    live.debug("heal", {})
    assert live.world()["player"]["health"] == live.world()["player"]["max_health"]
    money = live.world()["player"]["money"]
    live.debug("money", {"amount": 100})
    assert live.world()["player"]["money"] == money + 100
    assert "error" in live.debug("spawn", {"map": "deep", "place": "nowhere", "template": "x"})
    assert "error" in live.debug("give", {"item": "no_such_thing"})
    assert "error" in live.debug("fly", {})


def test_live_world_through_the_api(server):
    _call(server, "api/live/start", {"pack": "hollow", "seed": 2})
    _, body = _call(server, "api/live/debug", {"action": "skip", "turns": 3})
    assert json.loads(body)["message"] == "3 turns passed."
    _, body = _call(server, "api/live/world")
    world = json.loads(body)
    assert world["turn"] == 3
    _, body = _call(server, "api/live/npc?uid=" + str(world["npcs"][0]["uid"]))
    assert json.loads(body)["uid"] == world["npcs"][0]["uid"]


def test_live_feed_carries_the_radio_when_the_engine_has_one(root):
    pytest.importorskip("engine.model.comms")
    live = LiveManager(root)
    live.start(root / "hollow", seed=3)
    live.debug("skip", {"turns": 200})
    radio = [e for e in live.world()["events"] if e["category"] == "radio"]
    assert radio and all(e["text"] for e in radio)
    turns = [e["turn"] for e in live.world()["events"]]
    assert turns == sorted(turns)
