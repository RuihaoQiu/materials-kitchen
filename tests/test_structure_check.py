"""The structure-check skill's script reports the facts its checklist relies on."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from materials_kitchen.paths import PROJECT_ROOT

ase_build = pytest.importorskip("ase.build")
ase_io = pytest.importorskip("ase.io")

SCRIPT = PROJECT_ROOT / ".agents" / "skills" / "structure-check" / "scripts" / "check_structure.py"
SLAB_VACUUM_A = 7.5
FIXED_LAYER_ATOMS = 8


def check(atoms, folder: Path) -> dict:
    path = folder / "POSCAR"
    ase_io.write(path, atoms, format="vasp")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def test_flags_atoms_on_top_of_each_other(tmp_path: Path) -> None:
    atoms = ase_build.bulk("Si", "diamond", a=5.43)
    atoms.positions[1] = atoms.positions[0] + 0.5
    assert check(atoms, tmp_path)["closest_pair"]["too_close"]


def test_a_sound_crystal_is_not_flagged(tmp_path: Path) -> None:
    assert not check(ase_build.bulk("Si", "diamond", a=5.43), tmp_path)["closest_pair"]["too_close"]


def test_reports_slab_vacuum_across_the_periodic_boundary(tmp_path: Path) -> None:
    slab = ase_build.fcc111("Cu", (2, 2, 4), vacuum=SLAB_VACUUM_A)
    gaps = check(slab, tmp_path)["largest_gap_along_each_cell_vector_A"]
    assert gaps[2] == pytest.approx(2 * SLAB_VACUUM_A, abs=1e-3)


def test_counts_fixed_atoms_that_survived_conversion(tmp_path: Path) -> None:
    from ase.constraints import FixAtoms

    slab = ase_build.fcc111("Cu", (2, 2, 4), vacuum=SLAB_VACUUM_A)
    slab.set_constraint(FixAtoms(indices=range(FIXED_LAYER_ATOMS)))
    assert check(slab, tmp_path)["constrained_atoms"] == FIXED_LAYER_ATOMS
