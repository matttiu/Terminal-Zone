"""What `pip install` ships: the editor's whole page, not just index.html."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_package_data_covers_every_editor_file():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = config["tool"]["setuptools"]["package-data"]["engine.editor"]
    package = ROOT / "engine" / "editor"
    shipped = {p for pattern in patterns for p in package.glob(pattern) if p.is_file()}
    static = {p for p in (package / "static").rglob("*") if p.is_file()}
    missing = sorted(p.relative_to(package).as_posix() for p in static - shipped)
    assert not missing, f"pip install would leave these out: {missing}"
