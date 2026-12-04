"""Storage layout, provenance bundles and task records."""

import hashlib
import json
from pathlib import Path

import pytest

from materials_kitchen import storage

TASK_ENTRIES = ("inputs", "outputs", "code", "plan.md", "decisions.md", "report.md")


def test_layout_creates_every_storage_directory(tmp_path: Path) -> None:
    root = storage.ensure_layout(tmp_path)
    assert all((root / name).is_dir() for name in storage.LAYOUT)


def test_identical_samples_get_separate_bundles(tmp_path: Path) -> None:
    root = storage.ensure_layout(tmp_path)
    first, second = (
        storage.save_sample(root, "fixture", "record", b"sample", "fixture.test") for _ in range(2)
    )
    assert first != second


def test_bundle_records_bytes_checksum_identifier_and_utc_time(tmp_path: Path) -> None:
    bundle = storage.save_sample(
        storage.ensure_layout(tmp_path), "fixture", "record", b"sample", "fixture.test"
    )
    record = json.loads((bundle / "provenance.json").read_text())
    assert (bundle / "artifact").read_bytes() == b"sample"
    assert (record["bytes"], record["sha256"], record["identifier"]) == (
        6,
        hashlib.sha256(b"sample").hexdigest(),
        "record",
    )
    assert record["retrieved_at"].endswith("+00:00")


@pytest.mark.parametrize("task_id", ["../escape", "", "a/b", "a b", "x" * 81])
def test_unsafe_task_ids_are_rejected(tmp_path: Path, task_id: str) -> None:
    with pytest.raises(ValueError):
        storage.create_task(storage.ensure_layout(tmp_path), task_id)


def test_new_task_has_empty_record_and_note_files(tmp_path: Path) -> None:
    task = storage.create_task(storage.ensure_layout(tmp_path), "fixture-task")
    record = json.loads((task / "task.json").read_text())
    assert record["jobs"] == [] and record["budget"]["cpu_hours"] is None
    assert all((task / name).exists() for name in TASK_ENTRIES)


def test_existing_task_is_never_overwritten(tmp_path: Path) -> None:
    root = storage.ensure_layout(tmp_path)
    task = storage.create_task(root, "fixture-task")
    (task / "plan.md").write_text("preserve")
    with pytest.raises(FileExistsError):
        storage.create_task(root, "fixture-task")
    assert (task / "plan.md").read_text() == "preserve"
