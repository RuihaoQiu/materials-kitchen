"""Engine input scaffolds, output inspection and local inventory; no scientific execution."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from ase.io import read

from materials_kitchen import compute, engines
from materials_kitchen.paths import FIXTURES_DIR

ORIGIN = {"sha256": "fixture", "record_id": "sample"}
LARGE_OUTPUT_LINES = 300_000  # about 4 MB, past the 2 MiB prefix that used to be read


@pytest.fixture(scope="module")
def atoms():
    return read(FIXTURES_DIR / "structure.extxyz")


@pytest.fixture
def no_processes():
    with patch.object(compute.subprocess, "run", side_effect=AssertionError("process")) as run:
        yield run


@pytest.mark.parametrize("engine", engines.INPUTS)
def test_structure_round_trips_without_starting_a_process(
    engine: str, atoms, tmp_path: Path, no_processes
) -> None:
    filename, format_name, _, _ = engines.INPUTS[engine]
    engines.prepare(engine, atoms, tmp_path / engine, source=ORIGIN)
    lammps_types = {"Z_of_type": {1: 14}} if engine == "lammps" else {}
    restored = read(tmp_path / engine / filename, format=format_name, **lammps_types)
    assert restored.get_chemical_symbols() == atoms.get_chemical_symbols()
    np.testing.assert_allclose(restored.positions, atoms.positions, atol=1e-9)
    if engine != "cp2k":  # plain XYZ carries no cell; it is kept in provenance instead
        np.testing.assert_allclose(restored.cell, atoms.cell, atol=1e-9)


@pytest.mark.parametrize("engine", engines.INPUTS)
def test_provenance_records_origin_geometry_and_file_checksums(
    engine: str, atoms, tmp_path: Path
) -> None:
    target = tmp_path / engine
    engines.prepare(engine, atoms, target, source=ORIGIN)
    record = json.loads((target / "provenance.json").read_text())
    assert (record["source"], record["length_unit"], record["periodicity"]) == (
        ORIGIN,
        "angstrom",
        [True] * 3,
    )
    np.testing.assert_allclose(record["cell"], atoms.cell)
    for name, digest in record["files"].items():
        assert hashlib.sha256((target / name).read_bytes()).hexdigest() == digest


@pytest.mark.parametrize("engine", engines.INPUTS)
def test_scaffold_has_template_but_no_licensed_inputs(engine: str, atoms, tmp_path: Path) -> None:
    _, _, template, _ = engines.INPUTS[engine]
    engines.prepare(engine, atoms, tmp_path / engine)
    assert (tmp_path / engine / template).read_text()
    assert not (tmp_path / engine / "POTCAR").exists()


@pytest.mark.parametrize("engine", engines.INPUTS)
def test_existing_scaffold_is_never_overwritten(engine: str, atoms, tmp_path: Path) -> None:
    filename = engines.INPUTS[engine][0]
    engines.prepare(engine, atoms, tmp_path / engine)
    before = (tmp_path / engine / filename).read_bytes()
    with pytest.raises(FileExistsError):
        engines.prepare(engine, atoms, tmp_path / engine)
    assert (tmp_path / engine / filename).read_bytes() == before


@pytest.mark.parametrize("engine", engines.INPUTS)
def test_fixture_markers_never_claim_convergence(engine: str) -> None:
    result = engines.inspect_output(engine, FIXTURES_DIR / f"{engine}.out")
    assert "converged" not in result
    if engine == "gpumd":
        assert result["numeric_rows"] == 2 and "do not establish" in result["completion"]
    else:
        assert result["completion_marker_seen"]


def test_missing_marker_is_not_success(tmp_path: Path) -> None:
    path = tmp_path / "output"
    path.write_text("unfinished\n")
    assert not engines.inspect_output("vasp", path)["completion_marker_seen"]


@pytest.mark.parametrize("engine", ["vasp", "cp2k", "lammps"])
def test_marker_at_the_end_of_a_large_output_is_seen(engine: str, tmp_path: Path) -> None:
    path = tmp_path / "output"
    path.write_text("padding line\n" * LARGE_OUTPUT_LINES + engines.COMPLETION_MARKERS[engine])
    assert engines.inspect_output(engine, path)["completion_marker_seen"]


@pytest.mark.parametrize(("header", "species"), [("nep4 2 Si O\n", 2), ("nep3_zbl 1 Si\n", 1)])
def test_nep_text_header_declares_species(tmp_path: Path, header: str, species: int) -> None:
    path = tmp_path / "nep.txt"
    path.write_text(header)
    assert len(engines.model_metadata(path)["species"]) == species


@pytest.mark.parametrize(
    "header", ["pickle blob", "nep4 2 Si", "nep4 0", "nep9 1 Si", "nep4 -1 Si"]
)
def test_non_nep_or_inconsistent_header_is_rejected(tmp_path: Path, header: str) -> None:
    path = tmp_path / "nep.txt"
    path.write_text(header)
    with pytest.raises(ValueError):
        engines.model_metadata(path)


def test_inventory_checks_visibility_without_running_engines(isolated_settings: Path) -> None:
    with (
        patch.object(engines.shutil, "which", return_value=None),
        patch.object(engines.importlib.util, "find_spec", return_value=None),
        patch.object(compute.subprocess, "run") as run,
    ):
        result = engines.inventory()
    assert "awaiting" in result["vasp"]["status"] and "awaiting" in result["pytorch"]["status"]
    assert result["nep"]["status"] == "metadata adapter only"
    run.assert_not_called()


def test_lammps_data_lists_each_type_mass(atoms, tmp_path: Path) -> None:
    # Pair styles other than eam/alloy take masses from the data file.
    engines.prepare("lammps", atoms, tmp_path / "lammps", source=ORIGIN)
    assert "Masses" in (tmp_path / "lammps" / "structure.data").read_text()
