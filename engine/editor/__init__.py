"""The content editor: ``terminal-zone --editor``.

A local web page for building and editing worlds without writing JSON: the
whole pack organised by concept, explained forms, graphs for maps, dialogue
and the story, a new-world wizard, and a live run of the game that shows
the simulation underneath. Everything is checked by the real loader before
anything is written. See docs/editor.md.

    workspace.py  packs, files, checks, saves and backups (no web code)
    jsontext.py   writes edits back without reformatting the file
    catalog.py    every field the engine reads: forms, help, refs, schemas
    refs.py       finds and renames every reference to an id
    newworld.py   the new world wizard: a mod or a standalone world
    schemas.py    JSON Schema files from the catalog (--export-schemas)
    live.py       a real game drawn to HTML, plus a snapshot of its world
    server.py     the 127.0.0.1 HTTP server and its JSON API
    static/       the page itself (plain HTML, CSS and JavaScript)
"""
from __future__ import annotations

import webbrowser
from pathlib import Path

DEFAULT_PORT = 8765


def run(pack: Path, port: int = DEFAULT_PORT, open_browser: bool = True) -> int:
    """Serve the editor for ``pack``'s folder until Ctrl+C."""
    from .server import make_server

    pack = Path(pack).resolve()
    try:
        server = make_server(pack.parent, pack.name, port)
    except OSError:
        server = make_server(pack.parent, pack.name, 0)  # the usual port is taken
    print(f"Terminal Zone editor: {server.url}")
    print(f"  editing packs in {pack.parent}")
    print("  press Ctrl+C here to stop it")
    if open_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEditor stopped.")
    finally:
        server.server_close()
    return 0
