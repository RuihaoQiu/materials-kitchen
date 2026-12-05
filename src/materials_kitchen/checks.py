"""Fixture-only local infrastructure checks. No scientific calculation, model or network use."""

import hashlib
import importlib
import importlib.metadata
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from materials_kitchen import compute, engines, storage, tasks
from materials_kitchen.paths import FIXTURES_DIR

# Distribution name -> module whose import proves the package is usable.
REQUIRED_PACKAGES = {
    "ase": "ase.io",
    "pymatgen": "pymatgen.core",
    "spglib": "spglib",
    "matplotlib": "matplotlib.pyplot",
    "pandas": "pandas",
    "pyarrow": "pyarrow.parquet",
    "scikit-learn": "sklearn",
    "h5py": "h5py",
    "requests": "requests",
}
STRUCTURE_FIXTURE = "structure.extxyz"
FIXTURE_ATOMS = 2
FIXTURE_THERMO_ROWS = 2
MOCK_BUDGET = {"cpu_hours": 2, "gpu_hours": 1}
CHECKS = [
    "artifact checksum and provenance",
    "ASE/pymatgen and CIF round-trip",
    "four engine input and output fixtures",
    "Parquet round-trip",
    "NEP header",
    "task layout and mock scheduler budget",
]


class LocalCheckFailed(RuntimeError):
    """A fixture check produced an unexpected result."""


def run_local_checks() -> dict[str, Any]:
    cache = storage.ensure_layout() / "cache"
    os.environ.setdefault("XDG_CACHE_HOME", str(cache))
    os.environ.setdefault("MPLCONFIGDIR", str(cache / "matplotlib"))
    versions = _package_versions()
    with tempfile.TemporaryDirectory(dir=cache) as temporary:
        root = storage.ensure_layout(Path(temporary))
        record, atoms = _check_bundle_round_trip(root)
        _check_engine_fixtures(root, atoms)
        _check_parquet_round_trip(root, record["bytes"])
        _check_nep_header()
        _check_task_and_mock_budget(root)
    return {"status": "passed", "versions": versions, "checks": CHECKS}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise LocalCheckFailed(message)


def _package_versions() -> dict[str, str]:
    for module in REQUIRED_PACKAGES.values():
        importlib.import_module(module)
    return {name: importlib.metadata.version(name) for name in REQUIRED_PACKAGES}


def _check_bundle_round_trip(root: Path) -> tuple[dict[str, Any], Any]:
    from ase.io import read, write
    from pymatgen.io.ase import AseAtomsAdaptor

    fixture = FIXTURES_DIR / STRUCTURE_FIXTURE
    bundle = storage.save_sample(
        root, "fixtures", fixture.name, fixture.read_bytes(), "repository fixture"
    )
    record = json.loads((bundle / "provenance.json").read_text(encoding="utf-8"))
    digest = hashlib.sha256((bundle / "artifact").read_bytes()).hexdigest()
    _require(record["sha256"] == digest, "bundle checksum does not match its provenance")
    atoms = read(bundle / "artifact", format="extxyz")
    pymatgen_atoms = AseAtomsAdaptor.get_structure(atoms).composition.num_atoms
    _require(pymatgen_atoms == len(atoms) == FIXTURE_ATOMS, "ASE/pymatgen atom counts differ")
    cif = root / "prepared" / "structure.cif"
    write(cif, atoms)
    _require(
        read(cif).get_chemical_symbols() == atoms.get_chemical_symbols(),
        "CIF round-trip changed the species",
    )
    return record, atoms


def _check_engine_fixtures(root: Path, atoms: Any) -> None:
    from ase.io import read

    for engine, (filename, format_name, template, _) in engines.INPUTS.items():
        output = root / "prepared" / engine
        engines.prepare(engine, atoms, output)
        _require(
            len(read(output / filename, format=format_name)) == len(atoms),
            f"{engine} structure round-trip changed the atom count",
        )
        _require((output / template).stat().st_size > 0, f"{engine} template is empty")
        result = engines.inspect_output(engine, FIXTURES_DIR / f"{engine}.out")
        _require(
            result.get("completion_marker_seen")
            or result.get("numeric_rows") == FIXTURE_THERMO_ROWS,
            f"{engine} output fixture was not recognised",
        )


def _check_parquet_round_trip(root: Path, size: int) -> None:
    import pandas as pd

    frame = pd.DataFrame({"artifact": ["fixture"], "bytes": [size]})
    table = root / "results" / "metadata.parquet"
    frame.to_parquet(table)
    _require(pd.read_parquet(table).equals(frame), "Parquet round-trip changed the table")


def _check_nep_header() -> None:
    species = engines.model_metadata(FIXTURES_DIR / "nep.header")["species"]
    _require(species == ["Si"], "NEP header species were not read")


def _check_task_and_mock_budget(root: Path) -> None:
    tasks.create_task(root, "readiness-fixture")
    actions = [entry["action"] for entry in tasks.ledger_entries(root, "readiness-fixture")]
    _require(actions == ["task", "attempt"], "new task ledger is not as expected")
    jobs = compute.MockJobs(**MOCK_BUDGET)
    job = jobs.submit(1, 1)
    try:
        jobs.submit(1, 1)
    except ValueError:
        pass
    else:
        raise LocalCheckFailed("mock scheduler accepted an over-budget job")
    jobs.cancel(job)
    refunded = jobs.jobs[job]["state"] == "canceled" and jobs.remaining == list(
        MOCK_BUDGET.values()
    )
    _require(refunded, "mock scheduler did not refund a canceled job")
