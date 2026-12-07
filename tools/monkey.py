"""A crash-hunting bot: plays thousands of random but plausible commands.

It is not trying to win. It is trying to find a sequence of inputs that raises
an exception the game did not mean to raise, or leaves it stuck. Every failure
prints the seed and the last commands, so it can be replayed exactly.

    python -m tools.monkey --games 20 --steps 400
"""
from __future__ import annotations

import argparse
import contextlib
import io
import os
import random
import sys
import tempfile
import traceback
from pathlib import Path

# The bot rests and autosaves; keep that away from the player's real saves.
os.environ.setdefault("TZ_HOME", tempfile.mkdtemp(prefix="tz-monkey-"))

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.content import loader  # noqa: E402

VERBS = [
    "look", "map", "scavenge", "status", "inv", "use", "equip", "reload", "talk",
    "fire", "loot", "trade", "buy", "sell", "leave", "pda", "bolt", "wait", "help",
    "move", "wear", "go", "x", "", "0", "1", "2", "3", "9", "drop", "rest", "aim",
    "examine", "g", "f", "quit", "wait 5", "sell", "buy", "talk",
    "aim", "cover", "throw", "scan", "sleep", "remove", "jobs", "accept", "journal",
    "abandon", "save", "wear", "j", "help gear", "help wear", "help", "track", "track off", "track 1",
    "take", "junk", "stash", "store", "retrieve", "sell junk", "drop junk", "store junk", "store all",
    "retrieve all", "pda log", "pda contacts", "pda sos", "pda notes", "pda quiet", "pda loud", "log",
]


def _arguments(game) -> list[str]:
    """Things a player might type after a verb, drawn from what is around them."""
    options = ["", "1", "2", "3", "0", "99", "nonsense", "all"]
    player = game.player
    location = player.location
    if location is not None:
        options += [n.name for n in location.neighbor_list()]
        options += [n.id for n in location.neighbor_list()]
        options += [npc.name.split(" ")[0] for npc in game.engine.npcs_at(location)]
        options += [c.name for c in location.corpses]
    options += [item.name for item in player.inventory]
    options += [item.id + " 5" for item in player.inventory]
    trader = game.engine.traders_at(location)
    if trader:
        options += [item.name for item in trader[0].stock]
    if rng_extra := getattr(game, "_monkey_items", None):
        options += rng_extra
    return options


def command_count_guard(game) -> bool:
    """Sanity checks between commands: state the UI relies on must hold."""
    player = game.player
    assert player.location is not None
    assert player.location.id in game.content.maps[player.map_id].locations
    assert all(item in player.inventory.items for item in player.worn_items())
    # Every screen must actually render, not merely build.
    from rich.console import Console

    scratch = Console(file=io.StringIO(), width=100, color_system=None)
    scratch.print(game.current_view()[0](96, 24))
    scratch.print(game.render.header(player, game.engine, game.title))
    scratch.print(game.render.status_bar(player, game.engine))
    scratch.print(game.render.minimap(game.engine.zone, player, game.engine, 40, 14))
    return False


def play(pack: str, seed: int, steps: int, quiet: bool = True) -> list[str] | None:
    """Play one game. Returns the failing command history, or None on success."""
    from engine.ui.game import Game

    rng = random.Random(seed)
    candidate = Path(pack)
    if candidate.is_dir():
        content = loader.load(candidate, root=ROOT / "content")
    else:
        content = loader.load(ROOT / "content" / pack)
    sink = io.StringIO()
    history: list[str] = []
    try:
        with contextlib.redirect_stdout(sink):
            game = Game.headless(content, seed=seed)
            # Hand the bot some of everything so it exercises every item path.
            for item_id in rng.sample(sorted(content.items), min(8, len(content.items))):
                game.player.inventory.add(content.make_item(item_id, 3))
            for _ in range(steps):
                if not game.running:
                    break
                if command_count_guard(game):
                    break
                if history and rng.random() < 0.25:
                    command = history[-1]  # Repeating is how confirmations happen.
                else:
                    verb = rng.choice(VERBS)
                    argument = rng.choice(_arguments(game))
                    command = f"{verb} {argument}".strip()
                history.append(command)
                game.execute(command)
    except Exception:  # noqa: BLE001 - reporting every crash is the point
        if not quiet:
            traceback.print_exc()
        history.append("!! " + traceback.format_exc().strip().splitlines()[-1])
        return history
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", default="hollow")
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--steps", type=int, default=300)
    parser.add_argument("--seed", type=int, default=0, help="first seed")
    args = parser.parse_args(argv)

    failures = 0
    for seed in range(args.seed, args.seed + args.games):
        history = play(args.pack, seed, args.steps, quiet=False)
        if history is not None:
            failures += 1
            print(f"FAIL seed={seed} after {len(history) - 1} commands")
            for line in history[-12:]:
                print("   ", line)
    print(f"{args.games - failures}/{args.games} games survived the monkey")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
