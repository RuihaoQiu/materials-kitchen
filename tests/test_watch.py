"""The live page's server: local, read-only, and limited to the kitchen's tasks."""

import json
import re
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from materials_kitchen import storage, tasks, watch

TASK = "watch-fixture"
pytestmark = pytest.mark.allow_hosts(["127.0.0.1"])


@pytest.fixture
def address(storage_root: Path) -> Iterator[str]:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK, goal="lattice constant")
    (tasks.attempt_folder(root, TASK, 1) / "inputs" / "INCAR").write_text("ENCUT = 520\n")
    server = watch.create_server(root, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def get(url: str, **headers: str) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5).read()


def status_of(request: urllib.request.Request) -> int:
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(request, timeout=5)
    return refused.value.code


def test_the_page_and_its_parts_are_served(address: str) -> None:
    page = get(address).decode()
    parts = re.findall(r'(?:src|href)="([a-z]+\.(?:js|css))"', page)
    assert len(parts) == 3 and all(get(f"{address}/{part}") for part in parts)


def test_a_task_is_served_as_json(address: str) -> None:
    assert json.loads(get(f"{address}/api/tasks/{TASK}"))["goal"] == "lattice constant"


def test_an_input_file_is_served_as_text(address: str) -> None:
    shown = json.loads(get(f"{address}/api/tasks/{TASK}/file?attempt=1&kind=inputs&path=INCAR"))
    assert shown["text"] == "ENCUT = 520\n"


@pytest.mark.parametrize(
    "path",
    [
        "/api/tasks/unknown",
        f"/api/tasks/{TASK}/file?attempt=1&kind=inputs&path=../attempt.json",
        f"/api/tasks/{TASK}/file?attempt=1&kind=..&path=task.json",
        f"/api/tasks/{TASK}/file?attempt=x&kind=inputs&path=INCAR",
        "/../pyproject.toml",
    ],
)
def test_anything_else_is_not_found(address: str, path: str) -> None:
    assert status_of(urllib.request.Request(address + path)) == 404


def test_a_request_under_another_host_name_is_refused(address: str) -> None:
    request = urllib.request.Request(f"{address}/api/tasks", headers={"Host": "evil.example"})
    assert status_of(request) == 403


def test_the_server_listens_on_this_computer_only(storage_root: Path) -> None:
    with watch.create_server(storage.ensure_layout(), port=0) as server:
        assert server.server_address[0] == "127.0.0.1"


def test_a_busy_port_names_the_address_to_open_and_the_way_out(storage_root: Path) -> None:
    root = storage.ensure_layout()
    with watch.create_server(root, port=0) as first:
        with pytest.raises(ValueError, match=rf"localhost:{first.server_port}/.*--port"):
            watch.create_server(root, port=first.server_port)
