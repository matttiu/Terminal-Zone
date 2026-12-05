"""Build the Windows release: dist/TerminalZone/ and a zip of it.

    pip install -e ".[build]"
    python tools/build_exe.py

The result is a folder players unzip and run:

    TerminalZone/
        TerminalZone.exe      double-click to play
        content/              every shipped world, as plain JSON - edit freely
        docs/                 player's guide, modding guide, ...
        README.txt
        _internal/            Python and libraries (leave alone)

``content/`` is copied next to the exe rather than packed inside it, so
modding works exactly as it does from a git checkout: edit the JSON, or put a
new pack folder in content/ and start it with ``--content``.

A folder build (not --onefile) on purpose: it starts faster, antivirus tools
flag it less often, and the content stays visible.
"""
from __future__ import annotations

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
    (APP / "README.txt").write_text(README.format(version=__version__), encoding="utf-8")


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
