"""Build the Windows release: dist/TerminalZone/ and a zip of it.

    pip install -e ".[build]"
    python tools/build_exe.py

The result is a folder players unzip and run:

    TerminalZone/
        TerminalZone.exe      double-click to play
        Content Editor.bat    double-click to edit the world in your browser
        content/              every shipped world, as plain JSON - edit freely
        docs/                 player's guide, modding guide, ...
        README.txt
        LICENSE.txt           the engine's licence (GPL v3); content/ has its own
        THIRD_PARTY_LICENSES.txt  Python and the libraries bundled in the exe
        _internal/            Python and libraries (leave alone)

``content/`` is copied next to the exe rather than packed inside it, so
modding works exactly as it does from a git checkout: edit the JSON, or put a
new pack folder in content/ and start it with ``--content``.

A folder build (not --onefile) on purpose: it starts faster, antivirus tools
flag it less often, and the content stays visible.
"""
from __future__ import annotations

import importlib.metadata as metadata
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
NAME = "TerminalZone"
APP = DIST / NAME

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine import __version__  # noqa: E402

# The libraries the game imports; their own dependencies are found from these.
RUNTIME_LIBRARIES = ["rich", "prompt_toolkit"]

DOCS = ["playing.md", "hollow.md", "modding.md", "quests.md"]

README = """\
TERMINAL ZONE {version}
=======================

PLAY
  Double-click TerminalZone.exe.

  The first time, Windows may say "Windows protected your PC". The game is
  not signed (signing costs money), so click "More info", then "Run anyway".

  Looks wrong (boxes, broken lines)? Run it from Windows Terminal, or start
  it with --ascii:   TerminalZone.exe --ascii
  Prefer simple scrolling text?                TerminalZone.exe --plain

  Your saves and settings live in %USERPROFILE%\\.terminal_zone, not in this
  folder, so you can replace this folder with a newer version safely.

EDIT
  Double-click "Content Editor.bat". The editor opens in your browser: forms
  for every item, character, job and dialogue, a map you can drag places
  around on, and a Play tab that runs your changes on the spot. To change
  The Hollow without touching it, use "+ New pack" to make a mod. Every
  save is checked first, and the old file is backed up to
  %USERPROFILE%\\.terminal_zone\\editor_backups. Close the black window to
  stop the editor.

MOD
  Everything in the world is plain JSON in the content\\ folder:
    content\\hollow       the main world, The Hollow
    content\\core         the original Zone
    content\\dark_valley  a small example mod built on core

  Make your own mod (open a terminal in this folder):
    TerminalZone.exe --new-pack content\\my_mod
    TerminalZone.exe --content content\\my_mod
    TerminalZone.exe --content content\\my_mod --validate

  The full modding guide is docs\\modding.md.

MORE
  docs\\playing.md   every command, combat, survival, trading, saving
  docs\\hollow.md    the world guide (story spoilers are folded away)
"""

EDITOR_BAT = """@echo off
rem Opens the Terminal Zone content editor in your browser.
rem Close this window to stop the editor.
cd /d "%~dp0"
TerminalZone.exe --editor
if errorlevel 1 pause
"""


def run_pyinstaller() -> None:
    command = [
        sys.executable, "-m", "PyInstaller",
        str(ROOT / "main.py"),
        "--name", NAME,
        "--onedir",
        "--console",
        "--noconfirm",
        "--clean",
        "--distpath", str(DIST),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
        # rich and prompt_toolkit load some modules lazily by name (rich's
        # unicode width tables, for one), which PyInstaller cannot see.
        "--collect-submodules", "rich",
        "--collect-submodules", "prompt_toolkit",
        "--collect-submodules", "engine",
        # The editor's page is data, not code; PyInstaller only finds code.
        "--add-data", f"{ROOT / 'engine' / 'editor' / 'static'}{os.pathsep}engine/editor/static",
    ]
    subprocess.run(command, check=True, cwd=ROOT)


def copy_payload() -> None:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(ROOT / "content", APP / "content", ignore=ignore, dirs_exist_ok=True)
    docs = APP / "docs"
    docs.mkdir(exist_ok=True)
    for name in DOCS:
        source = ROOT / "docs" / name
        if source.is_file():
            shutil.copy2(source, docs / name)
    shutil.copy2(ROOT / "CHANGELOG.md", APP / "CHANGELOG.md")
    shutil.copy2(ROOT / "LICENSE", APP / "LICENSE.txt")
    (APP / "THIRD_PARTY_LICENSES.txt").write_text(third_party_licenses(), encoding="utf-8")
    (APP / "README.txt").write_text(README.format(version=__version__), encoding="utf-8")
    # cmd.exe wants CRLF; newline= turns each "\n" into "\r\n" on any OS.
    (APP / "Content Editor.bat").write_text(EDITOR_BAT, encoding="utf-8", newline="\r\n")


def _runtime_distributions() -> list[metadata.Distribution]:
    """The bundled libraries and everything they pull in, without extras."""
    seen: dict[str, metadata.Distribution] = {}
    queue = list(RUNTIME_LIBRARIES)
    while queue:
        name = queue.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in seen:
            continue
        dist = metadata.distribution(name)
        seen[key] = dist
        for requirement in dist.requires or []:
            if "extra ==" in requirement:
                continue
            if ";" in requirement and "python_version" not in requirement and "sys_platform" not in requirement:
                continue
            queue.append(re.split(r"[\s;<>=!~\[(]", requirement, maxsplit=1)[0])
    return sorted(seen.values(), key=lambda d: d.metadata["Name"].lower())


def third_party_licenses() -> str:
    """Licence notices for Python and every library frozen into the exe."""
    rule = "=" * 72
    parts = [
        "Third-party software bundled in TerminalZone.exe",
        "",
        "The exe contains the Python interpreter and the libraries below, each",
        "under its own licence, reproduced here. It was built with PyInstaller,",
        "whose bootloader is GPL-2.0 with an exception that allows distributing",
        "the result under any licence.",
    ]
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        parts += ["", rule, f"Python {sys.version.split()[0]}", rule, "",
                  python_license.read_text(encoding="utf-8", errors="replace")]
    for dist in _runtime_distributions():
        texts = [
            f for f in (dist.files or [])
            if re.search(r"(LICEN[CS]E|COPYING|NOTICE)", f.name, re.IGNORECASE)
        ]
        parts += ["", rule, f"{dist.metadata['Name']} {dist.version}", rule]
        if not texts:
            parts += ["", f"Licence: {dist.metadata.get('License-Expression') or dist.metadata.get('License') or 'see the project page'}"]
        for path in texts:
            parts += ["", Path(dist.locate_file(path)).read_text(encoding="utf-8", errors="replace").strip()]
    return "\n".join(parts) + "\n"


def smoke_test() -> None:
    """Fail the build if the exe cannot load every shipped pack."""
    exe = APP / f"{NAME}.exe"
    for pack in sorted(p for p in (APP / "content").iterdir() if (p / "manifest.json").is_file()):
        result = subprocess.run(
            [str(exe), "--content", str(pack), "--validate"],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )
        if result.returncode != 0:
            raise SystemExit(f"exe failed to validate {pack.name}:\n{result.stdout}{result.stderr}")
        print(f"  ok  {pack.name}")
    result = subprocess.run(
        [str(exe), "--simulate", "20", "--seed", "1"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    if result.returncode != 0:
        raise SystemExit(f"exe failed a headless run:\n{result.stdout}{result.stderr}")
    print("  ok  20-turn headless run")
    page = APP / "_internal" / "engine" / "editor" / "static" / "index.html"
    if not page.is_file():
        raise SystemExit(f"the editor's page is missing from the build: {page}")
    print("  ok  editor page bundled")


def make_zip() -> Path:
    archive = DIST / f"{NAME}-{__version__}-windows.zip"
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(APP.rglob("*")):
            zf.write(path, Path(NAME) / path.relative_to(APP))
    return archive


def main() -> int:
    if sys.platform != "win32":
        print("note: this builds for the platform it runs on; the release targets Windows.")
    shutil.rmtree(APP, ignore_errors=True)
    run_pyinstaller()
    copy_payload()
    print("Smoke test:")
    smoke_test()
    archive = make_zip()
    print(f"Built {APP}")
    print(f"Zipped {archive} ({archive.stat().st_size / 1_000_000:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
