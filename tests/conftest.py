import os
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import config


@pytest.fixture
def isolated_settings(tmp_path: Path):
    """No real environment settings or .env file; yields the stand-in project root."""
    with patch.object(config, "PROJECT_ROOT", tmp_path), patch.dict(os.environ, {}, clear=True):
        yield tmp_path


@pytest.fixture
def storage_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point artifact storage at a temporary directory."""
    monkeypatch.setenv("MATERIALS_STORAGE_ROOT", str(tmp_path))
    return tmp_path
