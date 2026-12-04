"""Pinned public files: checksum-verified, cached once, never stored when wrong."""

import hashlib
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import pinned, sources

PAYLOAD = b"pinned fixture"


def pin(sha256: str) -> dict[str, pinned.PinnedFile]:
    return {"sample": pinned.PinnedFile("nep", "repo/revision/sample", sha256)}


def serve(payload: bytes):
    sample = sources.Sample(payload, "text/plain", "raw.githubusercontent.com")
    return patch.object(sources.HttpSource, "fetch", return_value=sample)


def test_verified_file_is_downloaded_once_then_reused(storage_root: Path) -> None:
    with patch.object(pinned, "PINNED_FILES", pin(hashlib.sha256(PAYLOAD).hexdigest())):
        with serve(PAYLOAD) as fetch:
            first = pinned.fetch_pinned_files()
            assert pinned.fetch_pinned_files() == first
    fetch.assert_called_once()


def test_corrupted_cache_is_reported_and_left_for_inspection(storage_root: Path) -> None:
    with patch.object(pinned, "PINNED_FILES", pin(hashlib.sha256(PAYLOAD).hexdigest())):
        with serve(PAYLOAD):
            cached = Path(pinned.fetch_pinned_files()["sample"])
        cached.write_bytes(b"corrupt")
        with pytest.raises(ValueError, match="checksum"):
            pinned.fetch_pinned_files()
    assert cached.read_bytes() == b"corrupt"


def test_mismatched_download_is_never_stored(storage_root: Path) -> None:
    with patch.object(pinned, "PINNED_FILES", pin("0" * 64)), serve(b"bad"):
        with pytest.raises(ValueError):
            pinned.fetch_pinned_files()
    assert not list((storage_root / "raw").rglob("sample"))
