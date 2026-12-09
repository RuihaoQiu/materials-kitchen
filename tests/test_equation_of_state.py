"""The equation-of-state skill's script recovers known parameters and flags bad scans."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from materials_kitchen.paths import PROJECT_ROOT

ase_eos = pytest.importorskip("ase.eos")

SCRIPT = PROJECT_ROOT / ".agents" / "skills" / "equation-of-state" / "scripts" / "fit_eos.py"
EV_PER_A3_IN_GPA = 160.21766
V0, E0, B0_GPA, B0_PRIME = 40.0, -10.0, 100.0, 4.0
SCAN = np.linspace(0.92 * V0, 1.08 * V0, 9)


def birch_murnaghan(volumes: np.ndarray) -> np.ndarray:
    return ase_eos.birchmurnaghan(volumes, E0, B0_GPA / EV_PER_A3_IN_GPA, B0_PRIME, V0)


def fit(volumes: np.ndarray, folder: Path, *extra_columns: np.ndarray) -> dict:
    points = folder / "ev.dat"
    np.savetxt(points, np.column_stack([volumes, birch_murnaghan(volumes), *extra_columns]))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(points)], capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def test_recovers_the_bulk_modulus_in_gpa(tmp_path: Path) -> None:
    bm = fit(SCAN, tmp_path)["fits"]["birchmurnaghan"]
    assert bm["B0_GPa"] == pytest.approx(B0_GPA, rel=1e-3)


def test_a_clean_bracketing_scan_has_no_warnings(tmp_path: Path) -> None:
    assert fit(SCAN, tmp_path)["warnings"] == []


def test_flags_a_scan_that_misses_the_minimum(tmp_path: Path) -> None:
    report = fit(SCAN[SCAN > V0 * 1.01], tmp_path)
    assert any("not bracketed" in warning for warning in report["warnings"])


def test_reads_only_volume_and_energy_from_a_wider_file(tmp_path: Path) -> None:
    pressures = np.linspace(50.0, -50.0, len(SCAN))
    bm = fit(SCAN, tmp_path, pressures)["fits"]["birchmurnaghan"]
    assert bm["B0_GPa"] == pytest.approx(B0_GPA, rel=1e-3)
