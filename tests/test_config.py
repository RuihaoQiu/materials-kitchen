"""Settings resolution: environment first, then the checkout's .env; same paths on every OS."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import config, sources


@pytest.fixture
def project(tmp_path: Path):
    with patch.object(config, "PROJECT_ROOT", tmp_path), patch.dict(os.environ, {}, clear=True):
        yield tmp_path


def test_uploads_default_to_storage_root_on_every_platform(project: Path) -> None:
    uploads = project / ".kitchen" / "uploads"
    uploads.mkdir(parents=True)
    assert sources.folder("uploads") == uploads.resolve()


def test_uploads_follow_configured_storage_root(project: Path, tmp_path_factory) -> None:
    storage = tmp_path_factory.mktemp("storage")
    (storage / "uploads").mkdir()
    os.environ["MATERIALS_STORAGE_ROOT"] = str(storage)
    assert sources.folder("uploads") == (storage / "uploads").resolve()


def test_any_setting_falls_back_to_env_file_without_entering_environment(project: Path) -> None:
    (project / ".env").write_text('MATERIALS_STORAGE_ROOT="/data/with space"\n', encoding="utf-8")
    assert config.storage_root() == Path("/data/with space")
    assert "MATERIALS_STORAGE_ROOT" not in os.environ


def test_environment_overrides_env_file(project: Path) -> None:
    (project / ".env").write_text("MATERIALS_COMPUTE_SSH=file-host\n", encoding="utf-8")
    os.environ["MATERIALS_COMPUTE_SSH"] = "environment-host"
    assert config.setting("MATERIALS_COMPUTE_SSH") == "environment-host"
