"""Storage layout and provenance bundles."""

import hashlib
import json
from pathlib import Path

from materials_kitchen import storage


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


def test_a_write_leaves_another_writers_unfinished_file_alone(tmp_path: Path) -> None:
    # Two `mk status --wait` calls on one task write job_status.json at the same time.
    target = tmp_path / "job_status.json"
    other_writer = tmp_path / "job_status.json.tmp"
    other_writer.write_text('{"state": "RUN"}\n')
    storage.write_json(target, {"state": "DONE"})
    assert other_writer.read_text() == '{"state": "RUN"}\n'
