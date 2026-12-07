"""The editor's local web server: a small JSON API plus the static page.

Standard library only. It listens on 127.0.0.1 and nowhere else, and since it
can write files, every API call must carry a token that only the page it
served knows. That stops another website open in the same browser from
quietly posting to it.
"""
from __future__ import annotations

import json
import mimetypes
import secrets
import sys
import threading
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import __version__
from . import catalog
from .live import LiveManager
from .workspace import Workspace, WorkspaceError

STATIC = Path(__file__).resolve().parent / "static"
# Fixed types: on Windows mimetypes reads the registry, which may call .js
# text/plain, and browsers refuse to run modules served like that.
TYPES = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml",
         ".json": "application/json", ".md": "text/markdown", ".png": "image/png", ".woff2": "font/woff2"}
MAX_BODY = 16 * 1024 * 1024


class EditorServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second server bind a port that is already
    # in use, so two editors would silently share one address.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, address, workspace: Workspace, default_pack: str) -> None:
        super().__init__(address, Handler)
        self.workspace = workspace
        self.default_pack = default_pack
        self.token = secrets.token_urlsafe(24)
        self.live = LiveManager(workspace.root)
        # Saves and checks copy the content folder; one at a time keeps that simple.
        self.write_lock = threading.Lock()

    @property
    def url(self) -> str:
        host, port = self.server_address[:2]
        return f"http://{host}:{port}/"


class Handler(BaseHTTPRequestHandler):
    server: EditorServer
    server_version = f"TerminalZoneEditor/{__version__}"

    def log_message(self, format, *args) -> None:  # noqa: A002 - signature is the stdlib's
        pass  # the terminal stays quiet; errors reach the page instead

    # --- plumbing -------------------------------------------------------------

    def _host_ok(self) -> bool:
        # Refuse requests addressed to another name (DNS rebinding).
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, message: str, status: int = 400) -> None:
        self._json({"error": message}, status)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise WorkspaceError("request too large")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise WorkspaceError("expected a JSON object")
        return data

    # --- routes ---------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        if not self._host_ok():
            return self._error("bad host", HTTPStatus.FORBIDDEN)
        url = urlparse(self.path)
        if url.path == "/":
            page = (STATIC / "index.html").read_text(encoding="utf-8")
            page = page.replace("{{TOKEN}}", self.server.token).replace("{{VERSION}}", __version__)
            return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        if url.path.startswith("/static/"):
            return self._static(url.path[len("/static/"):])
        if url.path.startswith("/api/"):
            return self._api("GET", url.path[5:], {k: v[0] for k, v in parse_qs(url.query).items()})
        self._error("not found", HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        if not self._host_ok():
            return self._error("bad host", HTTPStatus.FORBIDDEN)
        url = urlparse(self.path)
        if not url.path.startswith("/api/"):
            return self._error("not found", HTTPStatus.NOT_FOUND)
        try:
            body = self._body()
        except (ValueError, WorkspaceError) as error:
            return self._error(str(error))
        self._api("POST", url.path[5:], body)

    def _static(self, name: str) -> None:
        path = (STATIC / name).resolve()
        if STATIC not in path.parents or not path.is_file():
            return self._error("not found", HTTPStatus.NOT_FOUND)
        content_type = TYPES.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type.endswith("json"):
            content_type += "; charset=utf-8"
        self._send(200, path.read_bytes(), content_type)

    def _api(self, method: str, route: str, args: dict) -> None:
        if not secrets.compare_digest(self.headers.get("X-TZ-Token", ""), self.server.token):
            return self._error("missing or wrong editor token; reload the page", HTTPStatus.FORBIDDEN)
        handler = ROUTES.get((method, route))
        if handler is None:
            return self._error(f"unknown call {method} {route}", HTTPStatus.NOT_FOUND)
        try:
            self._json(handler(self.server, args))
        except WorkspaceError as error:
            self._error(str(error), HTTPStatus.CONFLICT)
        except (KeyError, TypeError, ValueError) as error:
            self._error(f"bad request: {error}")
        except Exception as error:  # noqa: BLE001 - report it to the page, keep serving
            traceback.print_exc()
            self._error(f"the editor hit an error: {error!r}", HTTPStatus.INTERNAL_SERVER_ERROR)


# --- API handlers -------------------------------------------------------------

def _state(server: EditorServer, _args: dict) -> dict:
    ws = server.workspace
    return {
        "version": __version__,
        "root": str(ws.root),
        "packs": ws.packs(),
        "defaultPack": server.default_pack,
        "backups": str(ws.backup_folder()),
        "catalog": catalog.bundle(),
    }


def _files(server: EditorServer, args: dict) -> dict:
    return {"files": server.workspace.files(args["pack"])}


def _file(server: EditorServer, args: dict) -> dict:
    return server.workspace.read(args["pack"], args["path"])


def _ids(server: EditorServer, args: dict) -> dict:
    return server.workspace.ids(args["pack"])


def _check(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return server.workspace.check(args["pack"], args["path"], args["data"])


def _save(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return server.workspace.save(
            args["pack"], args["path"], args["data"], args.get("digest", ""), bool(args.get("force")),
        )


def _project(server: EditorServer, args: dict) -> dict:
    return server.workspace.project(args["pack"])


def _check_many(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return server.workspace.check_many(args["pack"], dict(args.get("changes") or {}), list(args.get("deleted") or []))


def _save_many(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return server.workspace.save_many(
            args["pack"], dict(args.get("changes") or {}), dict(args.get("digests") or {}),
            bool(args.get("force")), list(args.get("deleted") or []),
        )


def _rename_many(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return server.workspace.rename_many(
            args["pack"], dict(args.get("changes") or {}), dict(args.get("digests") or {}),
            args["collection"], args["old"], args["new"], args.get("scope", ""),
        )


def _new_map(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return {"path": server.workspace.new_map(
            args["pack"], args["id"], args.get("name", ""), args.get("copyFrom", ""),
        )}


def _new_file(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return {"path": server.workspace.new_file(args["pack"], args["section"])}


def _base_maps(server: EditorServer, args: dict) -> dict:
    return {"maps": server.workspace.base_maps(args["pack"])}


def _inherited(server: EditorServer, args: dict) -> dict:
    return {"entries": server.workspace.inherited(args["pack"], args["section"])}


def _refs(server: EditorServer, args: dict) -> dict:
    return {"refs": server.workspace.references(args["pack"], args["collection"], args["id"], args.get("scope", ""))}


def _rename(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return server.workspace.rename(
            args["pack"], args["path"], args["data"], args.get("digest", ""),
            args["collection"], args["old"], args["new"], args.get("scope", ""),
        )


def _backups(server: EditorServer, args: dict) -> dict:
    return {"backups": server.workspace.backups(args["pack"], args["path"])}


def _backup(server: EditorServer, args: dict) -> dict:
    return {"data": server.workspace.read_backup(args["pack"], args["path"], args["name"])}


def _new_pack(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return {"pack": server.workspace.new_pack(args["name"], args["base"])}


def _new_world(server: EditorServer, args: dict) -> dict:
    with server.write_lock:
        return {"pack": server.workspace.new_world(args.get("spec") or {}), "packs": server.workspace.packs()}


def _new_world_options(server: EditorServer, _args: dict) -> dict:
    return {"packs": server.workspace.new_world_options()}


def _live_start(server: EditorServer, args: dict) -> dict:
    start = args.get("start")
    seed = args.get("seed")
    return server.live.start(
        server.workspace.pack_dir(args["pack"]),
        seed=int(seed) if seed not in (None, "") else None,
        start=(str(start[0]), str(start[1])) if start else None,
    )


def _live_command(server: EditorServer, args: dict) -> dict:
    return server.live.command(str(args.get("text", "")))


def _live_screen(server: EditorServer, _args: dict) -> dict:
    return server.live.screen()


def _live_world(server: EditorServer, args: dict) -> dict:
    return server.live.world(args.get("region") or None)


def _live_npc(server: EditorServer, args: dict) -> dict:
    return server.live.npc(int(args["uid"]))


def _live_debug(server: EditorServer, args: dict) -> dict:
    return server.live.debug(str(args.get("action", "")), args)


ROUTES = {
    ("GET", "state"): _state,
    ("GET", "files"): _files,
    ("GET", "file"): _file,
    ("GET", "ids"): _ids,
    ("GET", "project"): _project,
    ("POST", "check-many"): _check_many,
    ("POST", "save-many"): _save_many,
    ("POST", "rename-many"): _rename_many,
    ("POST", "check"): _check,
    ("POST", "save"): _save,
    ("POST", "new-map"): _new_map,
    ("POST", "new-file"): _new_file,
    ("GET", "base-maps"): _base_maps,
    ("GET", "inherited"): _inherited,
    ("GET", "refs"): _refs,
    ("POST", "rename"): _rename,
    ("GET", "backups"): _backups,
    ("GET", "backup"): _backup,
    ("POST", "new-pack"): _new_pack,
    ("POST", "new-world"): _new_world,
    ("GET", "new-world-options"): _new_world_options,
    ("POST", "live/start"): _live_start,
    ("POST", "live/command"): _live_command,
    ("GET", "live/screen"): _live_screen,
    ("GET", "live/world"): _live_world,
    ("GET", "live/npc"): _live_npc,
    ("POST", "live/debug"): _live_debug,
}


def make_server(root: Path, default_pack: str, port: int = 0) -> EditorServer:
    """Bind the editor to 127.0.0.1 (``port`` 0 picks a free one)."""
    return EditorServer(("127.0.0.1", port), Workspace(root), default_pack)
