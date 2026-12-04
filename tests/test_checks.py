"""Fixture-only infrastructure checks: they pass offline and fail loudly on bad results."""

from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import checks, engines, sources


@pytest.fixture
def offline_storage(storage_root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("MPLCONFIGDIR", str(storage_root / "mpl"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(storage_root / "cache"))
    return storage_root


def test_full_check_passes_with_temporary_storage_and_no_network(offline_storage: Path) -> None:
    with patch.object(sources.HttpSource, "fetch", side_effect=AssertionError("network")):
        result = checks.run_local_checks()
    assert result["status"] == "passed"
    assert set(result["versions"]) == set(checks.REQUIRED_PACKAGES)


def test_unexpected_fixture_result_fails_even_when_assertions_are_disabled(
    offline_storage: Path,
) -> None:
    wrong = {"format": "nep4", "species": ["X"], "bytes": 1}
    with patch.object(engines, "model_metadata", return_value=wrong):
        with pytest.raises(checks.LocalCheckFailed, match="NEP"):
            checks.run_local_checks()
