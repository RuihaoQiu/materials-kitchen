"""What the live page shows about a task, read from its ledger, notes and files.

Everything here is a fact already on record; the kitchen adds no scientific judgement.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from materials_kitchen import cooking, estimates, results, sources, tasks

TEXT_LIMIT_BYTES = 64 * 1024
# A search parameter starting with this sets how the API answers (fields, page size), not what.
API_SETTING = "_"
SCRIPTS = "scripts"
FILE_KINDS = ("inputs", "outputs", SCRIPTS)
# Licensed VASP data: shown nowhere, even on the owner's own computer.
LICENSED_NAMES = ("POTCAR",)
PREPARING = ("source", "prepare", "record", "add", "copy-inputs", "use-output", "use-remote")
# The last of these on an attempt's record decides its stage.
STAGE_OF_ACTION = dict.fromkeys(PREPARING, "preparing") | {
    "submit": "running",
    "collect": "analysing",
    "result": "analysing",
    "cancel": "cancelled",
    "outcome": "judged",
}
PLANNING = "planning"
RUNNING = "running"
# A job the scheduler no longer knows has ended too, so any other state means "ended".
STAGE_OF_JOB = dict.fromkeys(cooking.UNFINISHED_JOB, "waiting") | dict.fromkeys(
    cooking.RUNNING_JOBS, RUNNING
)
FAILED = "failed"
DROPPED = "dropped"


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
    """The start of one input file, output file or analysis script, as text."""
    if kind not in FILE_KINDS:
        raise ValueError(f"the kind is one of {', '.join(FILE_KINDS)}")
    number = tasks.resolve_attempt(root, task_id, attempt)
    folder = (tasks.attempt_folder(root, task_id, number) / kind).resolve()
    if kind == SCRIPTS:
        folder = tasks.task_folder(root, task_id).resolve()
        if name not in (results.saved_result(root, task_id, number) or {}).get(SCRIPTS, []):
            raise ValueError(f"{name} is not a script of attempt {number}'s result")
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
    stage = _stage(root, task_id, tasks.attempt_numbers(root, task_id)[-1], entries)
    if stage == "judged" and _is_written(folder, "report.md"):
        stage = "finished"
    dropped = tasks.dropped(entries)
    return {
        "task": task_id,
        "goal": record["goal"],
        "stage": DROPPED if dropped else stage,
        "dropped": dropped,
        "created_at": record["created_at"],
        "updated_at": entries[-1]["time"] if entries else record["created_at"],
    }


def _stage(root: Path, task_id: str, attempt: int, entries: list[dict[str, Any]]) -> str:
    """Where an attempt stands: the furthest its record has come since it was last prepared."""
    stage = PLANNING
    for entry in entries:
        reached = STAGE_OF_ACTION.get(entry["action"])
        if entry["attempt"] != attempt or reached is None:
            continue
        # Notes and scripts are also recorded after a job is sent; that is not preparing again.
        # Files and results are also saved after the verdict; that does not take it back.
        preparing_again = reached == "preparing" and stage != PLANNING
        judged_already = reached == "analysing" and stage == "judged"
        if not preparing_again and not judged_already:
            stage = reached
    status = estimates.last_status(root, task_id, attempt)
    if stage == RUNNING and status:
        return STAGE_OF_JOB.get(status["state"], "ended")
    return stage


def _attempt(
    root: Path, task_id: str, number: int, entries: list[dict[str, Any]]
) -> dict[str, Any]:
    folder = tasks.attempt_folder(root, task_id, number)
    record = json.loads((folder / tasks.ATTEMPT_RECORD).read_text(encoding="utf-8"))
    own = [entry for entry in entries if entry["attempt"] == number]
    outcomes = record.get("outcomes", [])
    estimate, status = _last(own, "estimate"), estimates.last_status(root, task_id, number)
    return {
        "number": number,
        "derived_from": record["derived_from"],
        "change": record["change"],
        "reason": record["reason"],
        "created_at": record["created_at"],
        "stage": _stage(root, task_id, number, entries),
        "outcome": outcomes[-1] if outcomes else None,
        "sources": [
            _source(entry) | {"attempt": number} for entry in own if entry["action"] == "source"
        ],
        "preview": _last(own, "preview"),
        "estimate": estimate,
        "job": _last(own, "submit"),
        "status": status,
        "expected_end": _expected_end(estimate, status),
        "usage": _last(own, "usage"),
        "history": [{"time": entry["time"], "action": entry["action"]} for entry in own],
        "inputs": _distinct_files(root, folder / "inputs"),
        "outputs": _files(folder / "outputs"),
        "result": results.saved_result(root, task_id, number),
    }


def _expected_end(estimate: dict[str, Any] | None, status: dict[str, Any] | None) -> str | None:
    """When a running job should end: at its own pace once it has progress, else as estimated."""
    if not estimate or not status or status["state"] not in cooking.RUNNING_JOBS:
        return None
    elapsed = status["run_seconds"] or 0
    seconds = estimate["minutes"] * cooking.SECONDS_PER_MINUTE
    if status["done"]:
        seconds = elapsed * max(estimate["steps"] / status["done"], 1)
    left = timedelta(seconds=seconds - elapsed)
    return (datetime.fromisoformat(status["checked_at"]) + left).isoformat()


def _add_inherited_sources(shown: list[dict[str, Any]]) -> None:
    """Give a recook its parent's sources too. A parent always has the lower number."""
    sources: dict[int, list[dict[str, Any]]] = {}
    for attempt in shown:
        attempt["sources"] = sources.get(attempt["derived_from"], []) + attempt["sources"]
        sources[attempt["number"]] = attempt["sources"]


def _fact(entry: dict[str, Any]) -> dict[str, Any]:
    return {"time": entry["time"]} | entry["arguments"] | (entry["result"] or {})


def _source(entry: dict[str, Any]) -> dict[str, Any]:
    """A saved source with the catalog's name for it and the search terms a reader cares about."""
    catalog = sources.CATALOG.get(entry["arguments"]["source"], {})
    params = entry["arguments"].get("params") or {}
    terms = {key: value for key, value in params.items() if not key.startswith(API_SETTING)}
    return _fact(entry) | {"name": catalog.get("name"), "terms": terms}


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
    followed_up = {attempt["derived_from"] for attempt in shown}
    return [
        {"attempt": a["number"], "text": text, "followed_up": a["number"] in followed_up}
        for a in shown
        if (text := _problem(a))
    ]


def _problem(attempt: dict[str, Any]) -> str | None:
    """Why an attempt went wrong: the chef's verdict, or the job's end until there is one."""
    if attempt["outcome"]:
        return attempt["outcome"]["note"] if attempt["outcome"]["verdict"] == FAILED else None
    state = attempt["status"] and attempt["status"]["state"]
    if state in cooking.KILLED_JOBS and attempt["stage"] != "cancelled":
        job_id = attempt["job"]["job_id"]
        return f"Job {job_id} ended with {state}: it failed, was killed or ran out of time."
    return None


def _notes(folder: Path) -> list[str]:
    return [name for name in tasks.TASK_NOTES if _is_written(folder, name)]


def _is_written(folder: Path, name: str) -> bool:
    """Whether the chef has written the note; a new task holds its empty template."""
    path = folder / name
    return path.is_file() and path.read_text(encoding="utf-8") != tasks.TASK_NOTES[name]
