"""The live page: a small read-only web server on this computer that shows the kitchen's tasks."""

import errno
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from materials_kitchen import task_view
from materials_kitchen.paths import DATA_DIR

LOCAL_ADDRESS = "127.0.0.1"
# A page elsewhere can point its own name at this computer; only these names are answered.
LOCAL_NAMES = ("127.0.0.1", "localhost")
DEFAULT_PORT = 8717
PAGE_FOLDER = DATA_DIR / "watch"
PAGE_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/chart.js": ("chart.js", "text/javascript; charset=utf-8"),
    "/page.js": ("page.js", "text/javascript; charset=utf-8"),
    "/page.css": ("page.css", "text/css; charset=utf-8"),
}
JSON_TYPE = "application/json; charset=utf-8"
TASKS_PATH = "/api/tasks"
PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
        "img-src 'self' data:"
    ),
}


def create_server(root: Path, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    """A server for the tasks in this storage, reachable from this computer only."""

    class Handler(PageHandler):
        storage_root = root

    try:
        return ThreadingHTTPServer((LOCAL_ADDRESS, port), Handler)
    except OSError as exc:
        if exc.errno != errno.EADDRINUSE:
            raise
        raise ValueError(
            f"port {port} is in use, most likely by a live page that is already running: "
            f"open http://localhost:{port}/, or start another with --port {port + 1}"
        ) from exc


class PageHandler(BaseHTTPRequestHandler):
    storage_root: Path

    def do_GET(self) -> None:
        if urlsplit(f"//{self.headers.get('Host', '')}").hostname not in LOCAL_NAMES:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        address = urlsplit(self.path)
        if address.path in PAGE_FILES:
            name, content_type = PAGE_FILES[address.path]
            self._send((PAGE_FOLDER / name).read_bytes(), content_type)
            return
        try:
            answer = _answer(self.storage_root, address.path, parse_qs(address.query))
        except (ValueError, LookupError) as exc:
            self._send(json.dumps({"error": str(exc)}).encode(), JSON_TYPE, HTTPStatus.NOT_FOUND)
            return
        self._send(json.dumps(answer).encode(), JSON_TYPE)

    def log_message(self, format: str, *args: Any) -> None:
        """Stay quiet: the page asks every few seconds."""

    def _send(self, body: bytes, content_type: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        self.send_response(status)
        headers = {"Content-Type": content_type, "Content-Length": str(len(body))} | PAGE_HEADERS
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


def _answer(root: Path, path: str, query: dict[str, list[str]]) -> Any:
    if path == TASKS_PATH:
        return task_view.task_list(root)
    if not path.startswith(f"{TASKS_PATH}/"):
        raise LookupError("no such page")
    task_id, *rest = unquote(path.removeprefix(f"{TASKS_PATH}/")).split("/")
    if not rest:
        return task_view.view(root, task_id)
    if rest != ["file"]:
        raise LookupError("no such page")
    attempt = int(query["attempt"][0])
    return task_view.file_text(root, task_id, attempt, query["kind"][0], query["path"][0])
