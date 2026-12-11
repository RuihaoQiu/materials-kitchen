"""What the live page shows about a task, read from its ledger, notes and files.

Everything here is a fact already on record; the kitchen adds no scientific judgement.
"""

import json
from pathlib import Path
from typing import Any

from materials_kitchen import tasks

TEXT_LIMIT_BYTES = 64 * 1024
FILE_KINDS = ("inputs", "outputs")
# Licensed VASP data: shown nowhere, even on the owner's own computer.
LICENSED_NAMES = ("POTCAR",)
PREPARING = ("source", "prepare", "record", "add", "copy-inputs", "use-output", "use-remote")
# The last of these on an attempt's record decides its stage.
STAGE_OF_ACTION = dict.fromkeys(PREPARING, "preparing") | {
    "submit": "running",
    "collect": "analysing",
    "cancel": "cancelled",
    "outcome": "judged",
}
PLANNING = "planning"
FAILED = "failed"


def task_list(root: Path) -> list[dict[str, Any]]:
    """Every task with its goal and stage, the latest work first."""
    folders = (root / "tasks").iterdir()
    names = [path.name for path in folders if (path / tasks.TASK_RECORD).is_file()]
    rows = [_row(root, name) for name in names]
    return sorted(rows, key=lambda row: row["updated_at"], reverse=True)


def view(root: Path, task_id: str) -> dict[str, Any]:
    """One task: where it stands, each attempt's record and files, its problems and its notes."""
    folder = tasks.task_folder(root, task_id)
    entries = tasks.ledger_entries(root, task_id)
    shown = [_attempt(root, task_id, n, entries) for n in tasks.attempt_numbers(root, task_id)]
    _add_inherited_sources(shown)
    usage = [entry["result"] for entry in entries if entry["action"] == "usage"]
    return _row(root, task_id) | {
        "folder": str(folder),
        "core_hours_used": round(sum(used["core_hours_used"] for used in usage), 3),
        "attempts": shown,
        "problems": _problems(shown),
        "notes": {name: (folder / name).read_text(encoding="utf-8") for name in _notes(folder)},
    }


def file_text(root: Path, task_id: str, attempt: int, kind: str, name: str) -> dict[str, Any]:
    """The start of one input or output file, as text."""
    if kind not in FILE_KINDS:
        raise ValueError(f"the kind is one of {', '.join(FILE_KINDS)}")
    number = tasks.resolve_attempt(root, task_id, attempt)
    folder = (tasks.attempt_folder(root, task_id, number) / kind).resolve()
    path = (folder / name).resolve()
    if not path.is_relative_to(folder) or not path.is_file():
        raise ValueError(f"attempt {number} has no file {name} in its {kind}")
    if path.name in LICENSED_NAMES:
        raise ValueError(f"{path.name} is licensed, so it is not shown")
    with path.open("rb") as stream:
        start = stream.read(TEXT_LIMIT_BYTES)
    size = path.stat().st_size
    text = start.decode(encoding="utf-8", errors="replace")
    return {"name": name, "bytes": size, "cut": size > len(start), "text": text}


def _row(root: Path, task_id: str) -> dict[str, Any]:
    folder = tasks.task_folder(root, task_id)
    entries = tasks.ledger_entries(root, task_id)
    record = json.loads((folder / tasks.TASK_RECORD).read_text(encoding="utf-8"))
    stage = _stage(entries, tasks.attempt_numbers(root, task_id)[-1])
    if stage == "judged" and _is_written(folder, "report.md"):
        stage = "finished"
    return {
        "task": task_id,
        "goal": record["goal"],
        "stage": stage,
        "created_at": record["created_at"],
        "updated_at": entries[-1]["time"] if entries else record["created_at"],
    }


def _stage(entries: list[dict[str, Any]], attempt: int) -> str:
    """Where an attempt stands: the furthest its record has come since it was last prepared."""
    stage = PLANNING
    for entry in entries:
        reached = STAGE_OF_ACTION.get(entry["action"])
        if entry["attempt"] != attempt or reached is None:
            continue
        # Notes and scripts are also recorded after a job is sent; that is not preparing again.
        if reached != "preparing" or stage == PLANNING:
            stage = reached
    return stage


def _attempt(
    root: Path, task_id: str, number: int, entries: list[dict[str, Any]]
) -> dict[str, Any]:
    folder = tasks.attempt_folder(root, task_id, number)
    record = json.loads((folder / tasks.ATTEMPT_RECORD).read_text(encoding="utf-8"))
    own = [entry for entry in entries if entry["attempt"] == number]
    outcomes = record.get("outcomes", [])
    return {
        "number": number,
        "derived_from": record["derived_from"],
        "change": record["change"],
        "reason": record["reason"],
        "created_at": record["created_at"],
        "stage": _stage(entries, number),
        "outcome": outcomes[-1] if outcomes else None,
        "sources": [
            _fact(entry) | {"attempt": number} for entry in own if entry["action"] == "source"
        ],
        "job": _last(own, "submit"),
        "usage": _last(own, "usage"),
        "history": [{"time": entry["time"], "action": entry["action"]} for entry in own],
        "inputs": _distinct_files(root, folder / "inputs"),
        "outputs": _files(folder / "outputs"),
    }


def _add_inherited_sources(shown: list[dict[str, Any]]) -> None:
    """Give a recook its parent's sources too. A parent always has the lower number."""
    sources: dict[int, list[dict[str, Any]]] = {}
    for attempt in shown:
        attempt["sources"] = sources.get(attempt["derived_from"], []) + attempt["sources"]
        sources[attempt["number"]] = attempt["sources"]


def _fact(entry: dict[str, Any]) -> dict[str, Any]:
    return {"time": entry["time"]} | entry["arguments"] | (entry["result"] or {})


def _last(entries: list[dict[str, Any]], action: str) -> dict[str, Any] | None:
    found = [entry for entry in entries if entry["action"] == action]
    return _fact(found[-1]) if found else None


def _files(folder: Path) -> list[dict[str, Any]]:
    paths = sorted(path for path in folder.rglob("*") if path.is_file() and not path.is_symlink())
    return [
        {
            "name": path.name,
            "path": path.relative_to(folder).as_posix(),
            "bytes": path.stat().st_size,
            "copies": 1,
        }
        for path in paths
    ]


def _distinct_files(root: Path, folder: Path) -> list[dict[str, Any]]:
    """The folder's files; those with the same name and content are listed once."""
    shown: dict[tuple[str, str], dict[str, Any]] = {}
    for file in _files(folder):
        sha256 = tasks.file_records(root, [folder / file["path"]])[0]["sha256"]
        first = shown.setdefault((file["name"], sha256), file | {"copies": 0})
        first["copies"] += 1
    return list(shown.values())


def _problems(shown: list[dict[str, Any]]) -> list[dict[str, Any]]:
    failed = [a for a in shown if a["outcome"] and a["outcome"]["verdict"] == FAILED]
    followed_up = {attempt["derived_from"] for attempt in shown}
    return [
        {
            "attempt": attempt["number"],
            "text": attempt["outcome"]["note"],
            "followed_up": attempt["number"] in followed_up,
        }
        for attempt in failed
    ]


def _notes(folder: Path) -> list[str]:
    return [name for name in tasks.TASK_NOTES if _is_written(folder, name)]


def _is_written(folder: Path, name: str) -> bool:
    """Whether the chef has written the note; a new task holds its empty template."""
    path = folder / name
    return path.is_file() and path.read_text(encoding="utf-8") != tasks.TASK_NOTES[name]
