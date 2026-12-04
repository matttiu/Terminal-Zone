"""Every shipped pack must keep loading. This is the modding contract."""
from __future__ import annotations

import json
import shutil

import pytest

from engine.content import loader
from engine.errors import ContentError

from .conftest import CONTENT, load_pack

SHIPPED = [p.name for p in CONTENT.iterdir() if (p / "manifest.json").is_file()]


@pytest.mark.parametrize("pack", SHIPPED)
def test_shipped_pack_loads(pack):
    content = load_pack(pack)
    assert content.maps
    assert content.start.map_id in content.maps


def test_layering_adds_without_replacing(core, dark_valley):
    assert set(core.maps) < set(dark_valley.maps)
    assert set(core.items) <= set(dark_valley.items)


def _copy_pack(tmp_path, name="core"):
    target = tmp_path / name
    shutil.copytree(CONTENT / name, target)
    return target


def test_unknown_location_field_is_rejected(tmp_path):
    pack = _copy_pack(tmp_path)
    path = pack / "maps" / "cordon.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["locations"][0]["colour_of_sky"] = "grey"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ContentError) as error:
        loader.load(pack)
    assert "colour_of_sky" in str(error.value)


def test_broken_link_names_the_file(tmp_path):
    pack = _copy_pack(tmp_path)
    path = pack / "maps" / "cordon.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["locations"][0]["links"].append("nowhere_at_all")
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ContentError) as error:
        loader.load(pack)
    assert "nowhere_at_all" in str(error.value)
    assert "cordon" in str(error.value)
