"""CLI error reporting at the user boundary."""

import sys
from unittest.mock import patch

import pytest

from materials_kitchen import cli


def test_missing_scientific_dependency_points_to_full_extra(capsys) -> None:
    missing = ModuleNotFoundError("No module named 'ase'", name="ase")
    with (
        patch.object(sys, "argv", ["mk", "check"]),
        patch.object(cli, "local_checks", side_effect=missing),
        pytest.raises(SystemExit) as stopped,
    ):
        cli.main()
    assert stopped.value.code == 2
    assert "uv sync --all-extras" in capsys.readouterr().err


def test_missing_internal_module_is_not_reported_as_missing_extra() -> None:
    broken = ModuleNotFoundError("internal", name="materials_kitchen.absent")
    with (
        patch.object(sys, "argv", ["mk", "check"]),
        patch.object(cli, "local_checks", side_effect=broken),
        pytest.raises(ModuleNotFoundError),
    ):
        cli.main()
