"""Artifact storage: the directory layout, provenance-recorded sample bundles and task records."""

import hashlib
import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from materials_kitchen import config

LAYOUT = ("raw", "prepared", "models", "results", "cache", "tasks", "provenance")
TASK_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}")
TASK_FOLDERS = ("code", "inputs", "outputs")
TASK_NOTES = ("plan", "decisions", "report")
EMPTY_BUDGET = dict.fromkeys(("cpu_hours", "gpu_hours", "wall_hours", "cost", "currency"))


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def write_json(path: Path, document: Any) -> None:
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def ensure_layout(root: Path | None = None) -> Path:
    root = root or config.storage_root()
    for name in LAYOUT:
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def save_sample(root: Path, source: str, identifier: str, payload: bytes, origin: str) -> Path:
    """Store retrieved bytes with their provenance in a new bundle under raw/."""
    # Unique directories keep retrieval provenance separate even for identical bytes.
    bundle = Path(tempfile.mkdtemp(prefix=f"{source}-", dir=root / "raw"))
    (bundle / "artifact").write_bytes(payload)
    record = {
        "source": source,
        "identifier": identifier,
        "origin": origin,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "bytes": len(payload),
        "retrieved_at": utc_now(),
    }
    write_json(bundle / "provenance.json", record)
    return bundle


def create_task(root: Path, task_id: str) -> Path:
    if not TASK_ID.fullmatch(task_id):
        raise ValueError("task ID must contain only letters, digits, underscores or hyphens")
    folder = root / "tasks" / task_id
    folder.mkdir(exist_ok=False)
    for name in TASK_FOLDERS:
        (folder / name).mkdir()
    record = {
        "goal": "",
        "constraints": [],
        "budget": dict(EMPTY_BUDGET),
        "sources": [],
        "jobs": [],
        "prepared_artifacts": [],
        "validation": [],
        "created_at": utc_now(),
    }
    write_json(folder / "task.json", record)
    for name in TASK_NOTES:
        (folder / f"{name}.md").write_text(f"# {name.title()}\n", encoding="utf-8")
    return folder
