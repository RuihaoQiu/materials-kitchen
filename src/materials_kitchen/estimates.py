"""What the chef expects of a job before it runs, and how far the job has come.

The chef makes the estimate and chooses how to count progress; the kitchen keeps both.
"""

import json
import re
import shlex
from pathlib import Path
from typing import Any

from materials_kitchen import storage, tasks
from materials_kitchen.remote_reads import check_read

STATUS_RECORD = "job_status.json"
LEADING_COUNT = re.compile(r"^\s*([0-9]+)", re.MULTILINE)


def record_estimate(
    root: Path,
    task_id: str,
    attempt: int,
    *,
    minutes: float,
    basis: str,
    expect: str,
    steps: int | None = None,
    progress: str | None = None,
) -> dict[str, Any]:
    """Keep the expected run time with its basis, the expected result, and how to count progress."""
    if minutes <= 0:
        raise ValueError("--minutes is the expected run time, above 0")
    if not basis.strip() or not expect.strip():
        raise ValueError("give the --basis of the time and the result you --expect")
    if (steps is None) != (progress is None):
        raise ValueError("--steps and --progress go together: the total, and what counts it")
    if progress is not None:
        check_read(shlex.split(progress))
    estimate = {
        "minutes": minutes,
        "basis": basis,
        "expect": expect,
        "steps": steps,
        "progress": progress,
    }
    tasks.record(root, task_id, attempt, "estimate", arguments=estimate)
    return estimate


def latest_estimate(root: Path, task_id: str, attempt: int) -> dict[str, Any] | None:
    found = [
        entry["arguments"]
        for entry in tasks.ledger_entries(root, task_id)
        if entry["action"] == "estimate" and entry["attempt"] == attempt
    ]
    return found[-1] if found else None


def count_done(output: str) -> int | None:
    """Add up the numbers that start the lines of a progress command's output."""
    counts = [int(number) for number in LEADING_COUNT.findall(output)]
    return sum(counts) if counts else None


def save_status(root: Path, task_id: str, attempt: int, status: dict[str, Any]) -> None:
    """Replace the attempt's last known job state. Every poll writes it, so it is not a record."""
    path = tasks.attempt_folder(root, task_id, attempt) / STATUS_RECORD
    storage.write_json(path, status | {"checked_at": storage.utc_now()})


def last_status(root: Path, task_id: str, attempt: int) -> dict[str, Any] | None:
    path = tasks.attempt_folder(root, task_id, attempt) / STATUS_RECORD
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
