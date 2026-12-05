"""Render the full-screen layout to text, for eyeballing changes and for tests.

    python -m tools.screenshot --size 120x36 "go 1" "map"

Commands run in order; the screen after the last one is printed. An empty
command ("") presses Enter, which turns the page of a long screen.
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rich.console import Console  # noqa: E402

from engine.content import loader  # noqa: E402


def screenshot(pack: str, commands: list[str], width: int = 120, height: int = 36,
               seed: int = 3, color: bool = False) -> str:
    from engine.ui.frontend import ScreenFrontend
    from engine.ui.game import Game

    console = Console(
        file=io.StringIO(), width=width, height=height, record=True,
        color_system="truecolor" if color else None, force_terminal=color, legacy_windows=False,
    )
    frontend = ScreenFrontend(console)
    frontend.unicode = True
    candidate = Path(pack)
    content = (
        loader.load(candidate, root=ROOT / "content") if candidate.is_dir()
        else loader.load(ROOT / "content" / pack)
    )
    game = Game(content, seed=seed, frontend=frontend)
    frontend.game = game
    game.welcome()
    for command in commands:
        if command == "":
            game.view_page += 1  # like pressing Enter: next page of a long screen
        else:
            game.execute(command)
    console.export_text(clear=True)
    frontend.draw()
    return console.export_text(styles=color)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commands", nargs="*")
    parser.add_argument("--pack", default="hollow")
    parser.add_argument("--size", default="120x36")
    parser.add_argument("--seed", type=int, default=3)
    parser.add_argument("--color", action="store_true")
    args = parser.parse_args(argv)
    width, height = (int(v) for v in args.size.lower().split("x"))
    sys.stdout.reconfigure(encoding="utf-8")
    print(screenshot(args.pack, args.commands, width, height, args.seed, args.color))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
