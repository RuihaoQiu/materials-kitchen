"""Configured folders: containment, size limits, capped listings and missing configuration."""

import os
from pathlib import Path

import pytest

from materials_kitchen import sources
from materials_kitchen.sources.base import LISTING_LIMIT
from materials_kitchen.sources.http import SAMPLE_LIMIT_BYTES

UPLOADS = sources.get("uploads")


@pytest.fixture
def upload_dir(isolated_settings: Path, tmp_path_factory) -> Path:
    directory = tmp_path_factory.mktemp("uploads")
    os.environ["MATERIALS_UPLOAD_DIR"] = str(directory)
    return directory


def test_selected_file_is_read(upload_dir: Path) -> None:
    (upload_dir / "sample.txt").write_bytes(b"fixture")
    assert UPLOADS.read_file("sample.txt") == b"fixture"


def test_path_escape_is_rejected(upload_dir: Path) -> None:
    (upload_dir.parent / "outside.txt").write_bytes(b"outside")
    with pytest.raises(ValueError):
        UPLOADS.read_file("../outside.txt")


def test_oversized_file_is_rejected(upload_dir: Path) -> None:
    (upload_dir / "large").write_bytes(b"x" * (SAMPLE_LIMIT_BYTES + 1))
    with pytest.raises(ValueError, match="bounded"):
        UPLOADS.read_file("large")


def test_directory_is_not_read_as_a_file(upload_dir: Path) -> None:
    (upload_dir / "directory").mkdir()
    with pytest.raises(ValueError):
        UPLOADS.read_file("directory")


def test_listing_is_capped(upload_dir: Path) -> None:
    for index in range(LISTING_LIMIT + 1):
        (upload_dir / f"file-{index}").touch()
    assert len(UPLOADS.list_names()) == LISTING_LIMIT


def test_unconfigured_folder_is_pending(isolated_settings: Path) -> None:
    with pytest.raises(sources.Pending):
        sources.get("group").directory()


def test_configured_file_is_not_a_directory(isolated_settings: Path) -> None:
    path = isolated_settings / "file"
    path.write_text("fixture")
    os.environ["GROUP_CALCULATIONS_DIR"] = str(path)
    with pytest.raises(ValueError):
        sources.get("group").directory()


def test_licensed_potcars_are_never_read(isolated_settings: Path) -> None:
    (isolated_settings / "POTCAR").write_text("fixture placeholder")
    os.environ["VASP_PP_PATH"] = str(isolated_settings)
    with pytest.raises(ValueError, match="presence-checked"):
        sources.get("vasp-potcar").read_file("POTCAR")
