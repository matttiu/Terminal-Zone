"""Terminal Zone entry point.

Loads a content pack and hands it to the engine. Everything specific to *this*
Zone lives under ``content/``; point ``--content`` at your own pack to play a
different one.

    python main.py                          play the stock Zone
    python main.py --content content/mine   play your own pack
    python main.py --validate               check a pack without playing
    python main.py --simulate 200           run A-Life headless and report
    python main.py --editor                 edit packs in the browser
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from engine import __version__, paths
from engine.content import loader
from engine.errors import ContentError, ZoneError
from engine.log import configure

# Resolved from the install, not the working directory, so the installed
# ``terminal-zone`` command and the exe find the shipped world from anywhere.
DEFAULT_PACK = str(paths.DEFAULT_PACK)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="terminal-zone",
        description="A system-driven survival sim that reads its whole world from JSON.",
    )
    parser.add_argument(
        "--content", default=DEFAULT_PACK,
        help="content pack directory (default: the shipped world, content/hollow)",
    )
    parser.add_argument(
        "--seed", type=int, default=None,
        help="seed the simulation for a reproducible run",
    )
    parser.add_argument(
        "--validate", action="store_true",
        help="load and check the content pack, then exit",
    )
    parser.add_argument(
        "--simulate", type=int, metavar="TURNS", default=0,
        help="run the world headless for TURNS turns and print a report",
    )
    parser.add_argument(
        "--plain", action="store_true",
        help="scrolling text instead of the full-screen layout",
    )
    parser.add_argument(
        "--ascii", action="store_true",
        help="draw with plain ASCII characters only (for limited terminals)",
    )
    parser.add_argument(
        "--new-pack", metavar="DIR", default=None,
        help="write a small working mod at DIR, built on --content, and exit",
    )
    parser.add_argument(
        "--editor", action="store_true",
        help="open the content editor in your browser (edits the packs beside --content)",
    )
    parser.add_argument(
        "--port", type=int, default=None,
        help="port for --editor (default 8765, or any free one)",
    )
    parser.add_argument(
        "--export-schemas", metavar="DIR", default=None,
        help="write JSON Schema files for pack files to DIR (for code editor autocomplete), and exit",
    )
    parser.add_argument("--version", action="version", version=f"Terminal Zone {__version__}")
    return parser.parse_args(argv)


def report_validation(content) -> int:
    print(f"OK  {content.describe()}")
    print(f"    packs loaded: {', '.join(content.packs)}")
    for zone in content.maps.values():
        quotas = sum(zone.quotas.values())
        print(
            f"    map '{zone.id}': {len(zone)} locations, "
            f"{len(zone.gateways())} gateways, quota {quotas}"
        )
    for warning in content.warnings:
        print(f"WARN {warning}")
    return 0


def simulate(content, turns: int, seed: int | None) -> int:
    """Run the world with no player input and summarise what A-Life did."""
    from engine.sim.engine import SimulationEngine

    engine = SimulationEngine(content, seed=seed)
    engine.start()
    start_population = len(engine.npcs)

    for _ in range(turns):
        engine.tick()

    print(f"Simulated {turns} turns (seed {seed}).")
    print(f"  population: {start_population} -> {len(engine.npcs)}")

    by_map: dict[str, int] = {}
    by_faction: dict[str, int] = {}
    for npc in engine.npcs:
        by_map[npc.map_id or "?"] = by_map.get(npc.map_id or "?", 0) + 1
        by_faction[npc.faction] = by_faction.get(npc.faction, 0) + 1
    print("  by map:     " + ", ".join(f"{k}={v}" for k, v in sorted(by_map.items())))
    print("  by faction: " + ", ".join(f"{k}={v}" for k, v in sorted(by_faction.items())))

    corpses = sum(len(loc.corpses) for zone in content.maps.values() for loc in zone)
    depleted = sum(
        1 for zone in content.maps.values() for loc in zone
        if loc.max_resources and not loc.has_resources
    )
    print(f"  corpses left: {corpses}   depleted nodes: {depleted}")

    occupied = {npc.location_id for npc in engine.npcs}
    total_nodes = sum(len(zone) for zone in content.maps.values())
    print(f"  nodes occupied: {len(occupied)}/{total_nodes}")
    print(f"  pda events: {len(engine.pda)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    configure()

    if args.export_schemas:
        from engine.editor import schemas

        written = schemas.export(Path(args.export_schemas))
        print(f"Wrote {len(written) - 1} schemas to {Path(args.export_schemas)}.")
        print(f"For VS Code, copy the 'json.schemas' list from {written[-1].name} into .vscode/settings.json.")
        return 0

    pack = Path(args.content)
    if args.new_pack:
        from engine.scaffold import create_pack

        try:
            target = create_pack(Path(args.new_pack), pack)
        except ContentError as error:
            print(f"Could not create the pack:\n  {error}", file=sys.stderr)
            return 2
        launcher = Path(sys.executable).name if paths.is_frozen() else "python main.py"
        print(f"Created {target}. Play it:  {launcher} --content {target}")
        return 0

    if args.editor:
        from engine import editor

        if not (pack / loader.MANIFEST).is_file():
            print(f"No content pack at {pack}", file=sys.stderr)
            return 2
        return editor.run(pack, port=args.port or editor.DEFAULT_PORT)

    try:
        content = loader.load(pack)
    except ContentError as error:
        print(f"Content error in {pack}:\n  {error}", file=sys.stderr)
        return 2

    if args.validate:
        return report_validation(content)
    if args.simulate:
        return simulate(content, args.simulate, args.seed)

    from engine.ui.frontend import choose_frontend
    from engine.ui.session import Session

    from engine import settings

    prefs = settings.load()
    frontend = choose_frontend(plain=args.plain or prefs["plain"], ascii_only=args.ascii or prefs["ascii"])
    try:
        frontend.run(Session(content, args.seed, frontend))
    except ZoneError as error:
        print(f"Engine error: {error}", file=sys.stderr)
        return 1
    return 0


def _run_frozen() -> int:
    """The exe's entry: same as ``main``, but never vanish on an error.

    Double-clicking the exe opens a console that closes the moment the
    program exits, which would hide any error message before it can be read.
    """
    try:
        code = main()
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException:
        import traceback

        traceback.print_exc()
        code = 1
    if code and sys.stdin and sys.stdin.isatty():
        try:
            print()
            input("Press Enter to close.")
        except (EOFError, KeyboardInterrupt):
            pass
    return code


if __name__ == "__main__":
    raise SystemExit(_run_frozen() if paths.is_frozen() else main())
