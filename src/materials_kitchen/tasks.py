"""Tasks as recipes: numbered attempts and an append-only ledger of every kitchen action.

The kitchen records facts here (what ran, on which files, with which checksums). The chef's
reasoning belongs in the task's notes and in each attempt's change and reason.
"""

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from materials_kitchen import storage, version_stamp
from materials_kitchen.paths import PROJECT_ROOT

TASK_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}")
TASK_RECORD = "task.json"
LEDGER = "ledger.jsonl"
ATTEMPTS = "attempts"
ATTEMPT_RECORD = "attempt.json"
ATTEMPT_FOLDERS = ("inputs", "outputs")
# Note templates give structure only; every entry in them is the chef's to write.
TASK_NOTES = {
    "plan.md": """# Plan

## Goal

## Acceptance criteria
<!-- What result counts as done, with numbers where possible. -->

## Steps
""",
    "decisions.md": """# Decisions

One row per choice. Evidence is a source (paper, database record, documentation, an earlier
task) or "unverified" for a value recalled from memory.

| Setting | Value | Reason | Evidence | How to check |
| --- | --- | --- | --- | --- |
""",
    "report.md": """# Report

## Outcome

## Checked, and not checked

## Kitchen feedback
<!-- Anything missing, awkward or broken in MK. The owner can send it to MK's maintainers. -->
""",
}
EMPTY_BUDGET = dict.fromkeys(("cpu_hours", "gpu_hours", "wall_hours", "cost", "currency"))
FIRST_ATTEMPT = 1
DROP = "drop"


def create_task(root: Path, task_id: str, goal: str = "") -> Path:
    """Create a task with its notes, an empty ledger and attempt 1."""
    folder = _task_path(root, task_id)
    folder.mkdir(exist_ok=False)
    (folder / "code").mkdir()
    (folder / ATTEMPTS).mkdir()
    storage.write_json(
        folder / TASK_RECORD,
        {
            "goal": goal,
            "constraints": [],
            "budget": dict(EMPTY_BUDGET),
            "created_at": storage.utc_now(),
        },
    )
    for name, template in TASK_NOTES.items():
        (folder / name).write_text(template, encoding="utf-8")
    (folder / LEDGER).touch()
    record(root, task_id, None, "task", arguments={"goal": goal})
    _write_attempt(root, task_id, FIRST_ATTEMPT, derived_from=None, change=None, reason=None)
    return folder


def drop_task(root: Path, task_id: str, reason: str) -> dict[str, Any]:
    """Record that the owner stopped the task, and why; its record and files stay as they are."""
    if not reason.strip():
        raise ValueError("say why the task is dropped with --reason")
    return record(root, task_id, None, DROP, arguments={"reason": reason})


def dropped(entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """When and why the task was dropped, or None while it is open."""
    drops = [entry for entry in entries if entry["action"] == DROP]
    return (
        {"time": drops[-1]["time"], "reason": drops[-1]["arguments"]["reason"]} if drops else None
    )


def create_attempt(
    root: Path, task_id: str, *, change: str, reason: str, derived_from: int | None = None
) -> int:
    """Start a recook: a new attempt derived from an earlier one, with its change and reason."""
    if not change.strip() or not reason.strip():
        raise ValueError("a new attempt needs both --change and --reason")
    parent = resolve_attempt(root, task_id, derived_from)
    number = max(attempt_numbers(root, task_id)) + 1
    _write_attempt(root, task_id, number, derived_from=parent, change=change, reason=reason)
    return number


def attempt_numbers(root: Path, task_id: str) -> list[int]:
    attempts = task_folder(root, task_id) / ATTEMPTS
    return sorted(int(path.name) for path in attempts.iterdir() if path.name.isdigit())


def resolve_attempt(root: Path, task_id: str, number: int | None) -> int:
    """Return the requested attempt, or the latest one when none is given."""
    numbers = attempt_numbers(root, task_id)
    if number is None:
        return numbers[-1]
    if number not in numbers:
        raise ValueError(f"task {task_id} has no attempt {number}")
    return number


def attempt_folder(root: Path, task_id: str, number: int) -> Path:
    return task_folder(root, task_id) / ATTEMPTS / str(number)


def task_folder(root: Path, task_id: str) -> Path:
    folder = _task_path(root, task_id)
    if not (folder / TASK_RECORD).is_file():
        raise ValueError(f"unknown task {task_id}; create it with `mk task new {task_id}`")
    return folder


def file_records(root: Path, paths: list[Path]) -> list[dict[str, str]]:
    """Checksum each file (directories are expanded) and name it relative to storage."""
    files = [path for path in paths if path.is_file()]
    for directory in (path for path in paths if path.is_dir()):
        files.extend(sorted(child for child in directory.rglob("*") if child.is_file()))
    return [
        {"path": _display_path(root, path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in files
    ]


def task_paths(root: Path, task_id: str, paths: list[Path]) -> list[Path]:
    """Read a relative path from the current folder when it is there, else from the task's."""
    folder = task_folder(root, task_id)
    return [path if path.is_absolute() or path.exists() else folder / path for path in paths]


def attempt_for(root: Path, task_id: str, asked: int | None, paths: list[Path]) -> int:
    """Return the attempt asked for, else the one the paths are in, else the latest."""
    named = _attempt_named_by(root, task_id, paths) if asked is None else asked
    return resolve_attempt(root, task_id, named)


def _attempt_named_by(root: Path, task_id: str, paths: list[Path]) -> int | None:
    """Return the attempt whose folder holds the paths, or None when they name no attempt."""
    attempts = (task_folder(root, task_id) / ATTEMPTS).resolve()
    named = set()
    for path in paths:
        parts = path.resolve().relative_to(attempts).parts if _inside(path, attempts) else ()
        if parts and parts[0].isdigit():
            named.add(int(parts[0]))
    if len(named) > 1:
        listed = ", ".join(map(str, sorted(named)))
        raise ValueError(f"the paths are in attempts {listed}; choose one with --attempt")
    return named.pop() if named else None


def _inside(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder)


def task_files(root: Path, task_id: str, paths: list[Path]) -> list[Path]:
    """Return the given paths after checking each exists inside the task's folder."""
    folder = task_folder(root, task_id).resolve()
    paths = task_paths(root, task_id, paths)
    for path in paths:
        if not path.exists():
            raise ValueError(f"{path} does not exist")
        if not path.resolve().is_relative_to(folder):
            raise ValueError(
                f"{path} is outside task {task_id}; only its own files can be recorded"
            )
    return paths


def add_input(root: Path, task_id: str, attempt: int, bundle: Path, name: str) -> Path:
    """Copy a saved bundle's file into the attempt's inputs, logging the link to the bundle."""
    provenance = storage.verified_bundle(bundle)
    inputs = attempt_folder(root, task_id, attempt) / "inputs"
    target = inputs / name
    if Path(name).is_absolute() or not target.resolve().is_relative_to(inputs.resolve()):
        raise ValueError("the name must be a path inside the attempt's inputs")
    if target.exists():
        raise ValueError(f"{target} already exists; MK never overwrites an input")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(bundle / "artifact", target)
    record(
        root,
        task_id,
        attempt,
        "add",
        inputs=file_records(root, [bundle / "artifact"]),
        outputs=file_records(root, [target]),
        arguments={key: provenance[key] for key in ("source", "identifier")} | {"name": name},
    )
    return target


def record(
    root: Path,
    task_id: str,
    attempt: int | None,
    action: str,
    *,
    inputs: list[dict[str, str]] | None = None,
    outputs: list[dict[str, str]] | None = None,
    arguments: dict[str, Any] | None = None,
    result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append one fact to the task's ledger. Existing entries are never rewritten."""
    entry = {
        "time": storage.utc_now(),
        "action": action,
        "attempt": attempt,
        "arguments": arguments or {},
        "inputs": inputs or [],
        "outputs": outputs or [],
        "result": result,
    }
    with (task_folder(root, task_id) / LEDGER).open("a", encoding="utf-8") as ledger:
        ledger.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def ledger_entries(root: Path, task_id: str) -> list[dict[str, Any]]:
    text = (task_folder(root, task_id) / LEDGER).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line]


def summary(root: Path, task_id: str) -> dict[str, Any]:
    """What the chef needs to decide the next step: the goal and each attempt's history."""
    folder = task_folder(root, task_id)
    entries = ledger_entries(root, task_id)
    attempts = []
    for number in attempt_numbers(root, task_id):
        actions = [entry["action"] for entry in entries if entry["attempt"] == number]
        record_path = attempt_folder(root, task_id, number) / ATTEMPT_RECORD
        details = json.loads(record_path.read_text(encoding="utf-8"))
        outcomes = details.pop("outcomes", [])
        usage = [e["result"] for e in entries if e["attempt"] == number and e["action"] == "usage"]
        details |= {"outcome": outcomes[-1] if outcomes else None}
        details |= {"usage": usage[-1] if usage else None}
        attempts.append(details | {"actions": actions})
    task = json.loads((folder / TASK_RECORD).read_text(encoding="utf-8"))
    return {
        "task": task_id,
        "goal": task["goal"],
        "folder": str(folder),
        "dropped": dropped(entries),
        "attempts": attempts,
    }


def _task_path(root: Path, task_id: str) -> Path:
    if not TASK_ID.fullmatch(task_id):
        raise ValueError("task ID must contain only letters, digits, underscores or hyphens")
    return root / "tasks" / task_id


def _write_attempt(
    root: Path,
    task_id: str,
    number: int,
    *,
    derived_from: int | None,
    change: str | None,
    reason: str | None,
) -> None:
    folder = attempt_folder(root, task_id, number)
    folder.mkdir(exist_ok=False)
    for name in ATTEMPT_FOLDERS:
        (folder / name).mkdir()
    details = {"number": number, "derived_from": derived_from, "change": change, "reason": reason}
    kitchen = {"kitchen": version_stamp.version_stamp(PROJECT_ROOT)}
    storage.write_json(
        folder / ATTEMPT_RECORD, details | {"created_at": storage.utc_now()} | kitchen
    )
    record(root, task_id, number, "attempt", arguments=details, result=kitchen)


def _display_path(root: Path, path: Path) -> str:
    resolved = path.resolve()
    if resolved.is_relative_to(root.resolve()):
        return resolved.relative_to(root.resolve()).as_posix()
    return resolved.as_posix()
