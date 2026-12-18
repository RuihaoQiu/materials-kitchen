"""Artifact storage: the directory layout and provenance-recorded sample bundles."""

import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from materials_kitchen import config

LAYOUT = ("raw", "prepared", "models", "results", "cache", "tasks", "provenance")


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def write_json(path: Path, document: Any) -> None:
    """Replace the file in one step, so a reader (the live page) never sees half of it.

    The unfinished file has a name of its own, so two writers at once (two `mk status --wait`
    calls on one task) never move each other's file away.
    """
    handle, name = tempfile.mkstemp(prefix=f"{path.name}.", suffix=".tmp", dir=path.parent)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(json.dumps(document, indent=2) + "\n")
    Path(name).replace(path)


def ensure_layout(root: Path | None = None) -> Path:
    root = root or config.storage_root()
    for name in LAYOUT:
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def save_sample(
    root: Path,
    source: str,
    identifier: str,
    payload: bytes,
    origin: str,
    details: dict[str, Any] | None = None,
) -> Path:
    """Store retrieved bytes with their provenance (plus source-specific details) under raw/."""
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
    } | (details or {})
    write_json(bundle / "provenance.json", record)
    return bundle


def verified_bundle(bundle: Path) -> dict[str, Any]:
    """Return a saved bundle's provenance after checking its artifact is unchanged."""
    provenance = bundle / "provenance.json"
    if not (provenance.is_file() and (bundle / "artifact").is_file()):
        raise ValueError(f"{bundle} is not a saved source bundle")
    record = json.loads(provenance.read_text(encoding="utf-8"))
    if hashlib.sha256((bundle / "artifact").read_bytes()).hexdigest() != record["sha256"]:
        raise ValueError(f"{bundle} artifact no longer matches its provenance")
    return record
