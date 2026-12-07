"""The content editor: ``terminal-zone --editor``.

A local web page for editing a content folder's JSON with forms, a map view
and a live test run of the game, all checked by the real loader before
anything is written. See docs/editor.md.

    workspace.py  packs, files, checks, saves and backups (no web code)
    jsontext.py   writes edits back without reformatting the file
    hints.py      which fields name ids, take fixed words, or are long text
    live.py       a real game drawn to HTML for the play tab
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
