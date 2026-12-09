"""Saved sources reach a task's inputs through MK, keeping the link to the bundle they came from."""

import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from ase.io import read, write
from pymatgen.core import Lattice, Structure
from pymatgen.io.ase import AseAtomsAdaptor

from materials_kitchen import cli, sources, storage, tasks
from materials_kitchen.paths import FIXTURES_DIR

TASK = "bundle-fixture"
SILICON = Structure(Lattice.cubic(5.43), ["Si", "Si"], [[0, 0, 0], [0.25, 0.25, 0.25]])
ROCK_SALT = Structure(Lattice.cubic(5.64), ["Na", "Cl"], [[0, 0, 0], [0.5, 0.5, 0.5]])


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK)
    return root


def run(capsys: pytest.CaptureFixture, *arguments: str) -> dict:
    assert cli.main(list(arguments)) == 0
    return json.loads(capsys.readouterr().out)


def usage_error(capsys: pytest.CaptureFixture, *arguments: str) -> str:
    with pytest.raises(SystemExit) as stopped:
        cli.main(list(arguments))
    assert stopped.value.code == cli.USAGE_ERROR
    return capsys.readouterr().err


def mp_response(*materials: tuple[str, Structure]) -> bytes:
    records = [
        {
            "material_id": material_id,
            "formula_pretty": structure.formula,
            "structure": structure.as_dict(),
        }
        for material_id, structure in materials
    ]
    return json.dumps({"data": records, "meta": {}}).encode()


def save_mp(capsys: pytest.CaptureFixture, payload: bytes, *params: str) -> dict:
    sample = sources.Sample(payload, "application/json", "api.materialsproject.org")
    arguments = [item for param in params for item in ("--param", param)]
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        return run(capsys, "source", "mp", *arguments, "--save", "--task", TASK)


def two_material_bundle(capsys: pytest.CaptureFixture) -> str:
    payload = mp_response(("mp-149", SILICON), ("mp-22862", ROCK_SALT))
    return save_mp(capsys, payload, "material_ids=mp-149,mp-22862")["bundle"]


def save_nist_file(capsys: pytest.CaptureFixture, payload: bytes) -> Path:
    sample = sources.Sample(payload, "text/plain", "www.ctcms.nist.gov")
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        result = run(capsys, "source", "nist", "--param", "q=Cu", "--save", "--task", TASK)
    return Path(result["bundle"])


def save_uploaded_cif(root: Path, capsys: pytest.CaptureFixture, name: str = "si.cif") -> str:
    uploads = root / "uploads"
    uploads.mkdir()
    write(uploads / name, read(FIXTURES_DIR / "structure.extxyz"), format="cif")
    return run(capsys, "source", "uploads", "--file", name, "--save", "--task", TASK)["bundle"]


def inputs(root: Path) -> Path:
    return tasks.attempt_folder(root, TASK, 1) / "inputs"


# Structures straight from a saved bundle


def test_prepare_reads_the_chosen_record_of_a_saved_mp_bundle(root: Path, capsys) -> None:
    bundle = two_material_bundle(capsys)
    run(capsys, "prepare", "vasp", bundle, "--record", "mp-22862", "--task", TASK)
    poscar = read(inputs(root) / "vasp" / "POSCAR", format="vasp")
    assert sorted(poscar.get_chemical_symbols()) == ["Cl", "Na"]


def test_prepare_from_a_bundle_links_the_bundle_in_the_ledger(root: Path, capsys) -> None:
    bundle = two_material_bundle(capsys)
    run(capsys, "prepare", "vasp", bundle, "--record", "mp-22862", "--task", TASK)
    source_entry, prepare_entry = tasks.ledger_entries(root, TASK)[-2:]
    assert (prepare_entry["inputs"], prepare_entry["arguments"]["record"]) == (
        source_entry["outputs"],
        "mp-22862",
    )


def test_prepare_asks_which_record_when_a_bundle_holds_several(root: Path, capsys) -> None:
    bundle = two_material_bundle(capsys)
    error = usage_error(capsys, "prepare", "vasp", bundle, "--task", TASK)
    assert "mp-149" in error and "mp-22862" in error and not (inputs(root) / "vasp").exists()


def test_prepare_refuses_a_record_the_bundle_does_not_hold(root: Path, capsys) -> None:
    bundle = two_material_bundle(capsys)
    error = usage_error(capsys, "prepare", "vasp", bundle, "--record", "mp-1", "--task", TASK)
    assert "mp-1" in error and "mp-22862" in error


# MP now answers with AlphaID material IDs: mp-149 comes back as mp-aaaaaaft (149 in base 26, a = 0).
@pytest.mark.parametrize(("held", "asked"), [("mp-aaaaaaft", "mp-149"), ("mp-149", "mp-aaaaaaft")])
def test_prepare_finds_a_record_under_either_form_of_its_mp_id(
    root: Path, capsys, held: str, asked: str
) -> None:
    payload = mp_response((held, SILICON), ("mp-22862", ROCK_SALT))
    bundle = save_mp(capsys, payload, f"material_ids={asked},mp-22862")["bundle"]
    run(capsys, "prepare", "vasp", bundle, "--record", asked, "--task", TASK)
    poscar = read(inputs(root) / "vasp" / "POSCAR", format="vasp")
    assert poscar.get_chemical_symbols() == ["Si", "Si"]


def test_prepare_refuses_the_legacy_id_of_another_material(root: Path, capsys) -> None:
    bundle = save_mp(capsys, mp_response(("mp-aaaaaaft", SILICON)), "material_ids=mp-149")["bundle"]
    error = usage_error(capsys, "prepare", "vasp", bundle, "--record", "mp-148", "--task", TASK)
    assert "mp-148" in error and "mp-aaaaaaft" in error


def test_prepare_reads_a_saved_structure_file_in_the_format_given(root: Path, capsys) -> None:
    bundle = save_uploaded_cif(root, capsys)
    run(capsys, "prepare", "lammps", bundle, "--format", "cif", "--task", TASK)
    data = read(inputs(root) / "lammps" / "structure.data", format="lammps-data")
    assert len(data) == len(read(FIXTURES_DIR / "structure.extxyz"))


def test_prepare_reads_an_uploaded_file_in_the_format_its_name_shows(root: Path, capsys) -> None:
    bundle = save_uploaded_cif(root, capsys)
    run(capsys, "prepare", "lammps", bundle, "--task", TASK)
    data = read(inputs(root) / "lammps" / "structure.data", format="lammps-data")
    assert len(data) == len(read(FIXTURES_DIR / "structure.extxyz"))


def test_prepare_needs_a_format_when_the_uploaded_name_does_not_show_one(
    root: Path, capsys
) -> None:
    bundle = save_uploaded_cif(root, capsys, name="si-structure")
    assert "--format" in usage_error(capsys, "prepare", "lammps", bundle, "--task", TASK)


def test_preparing_again_names_the_option_that_replaces_the_structure(root: Path, capsys) -> None:
    bundle = save_uploaded_cif(root, capsys)
    run(capsys, "prepare", "vasp", bundle, "--task", TASK)
    assert "--replace" in usage_error(capsys, "prepare", "vasp", bundle, "--task", TASK)


def test_replace_rewrites_the_structure_and_keeps_the_chefs_files(root: Path, capsys) -> None:
    bundle = save_uploaded_cif(root, capsys)
    run(capsys, "prepare", "vasp", bundle, "--task", TASK)
    incar = inputs(root) / "vasp" / "INCAR"
    incar.write_text("ENCUT = 520\n")
    (inputs(root) / "vasp" / "POSCAR").write_text("edited by hand\n")
    run(capsys, "prepare", "vasp", bundle, "--task", TASK, "--replace")
    rewritten = read(inputs(root) / "vasp" / "POSCAR", format="vasp")
    assert (len(rewritten), incar.read_text()) == (2, "ENCUT = 520\n")


def test_replace_is_refused_once_the_attempt_was_submitted(root: Path, capsys) -> None:
    bundle = save_uploaded_cif(root, capsys)
    run(capsys, "prepare", "vasp", bundle, "--task", TASK)
    tasks.record(root, TASK, 1, "submit", result={"job_id": "1"})
    error = usage_error(capsys, "prepare", "vasp", bundle, "--task", TASK, "--replace")
    assert "mk attempt new" in error


def test_prepare_refuses_an_edited_bundle(root: Path, capsys) -> None:
    bundle = Path(two_material_bundle(capsys))
    (bundle / "artifact").write_bytes(mp_response(("mp-149", ROCK_SALT)))
    error = usage_error(capsys, "prepare", "vasp", str(bundle), "--task", TASK)
    assert "provenance" in error


# A plain structure for a Python or ASE script


def test_structure_target_writes_the_structure_without_a_template(root: Path, capsys) -> None:
    run(capsys, "prepare", "structure", str(FIXTURES_DIR / "structure.extxyz"), "--task", TASK)
    written = sorted(path.name for path in (inputs(root) / "structure").iterdir())
    assert written == ["provenance.json", "structure.extxyz"]


# Other saved files, such as a potential, copied into the inputs


def test_attempt_add_copies_a_saved_file_into_the_inputs(root: Path, capsys) -> None:
    bundle = save_nist_file(capsys, b"Cu EAM fixture\n")
    run(capsys, "attempt", "add", TASK, str(bundle), "lammps/Cu01.eam.alloy")
    assert (inputs(root) / "lammps" / "Cu01.eam.alloy").read_bytes() == b"Cu EAM fixture\n"


def test_attempt_add_links_the_copy_to_its_bundle(root: Path, capsys) -> None:
    bundle = save_nist_file(capsys, b"Cu EAM fixture\n")
    run(capsys, "attempt", "add", TASK, str(bundle), "lammps/Cu01.eam.alloy")
    source_entry, add_entry = tasks.ledger_entries(root, TASK)[-2:]
    assert add_entry["inputs"] == source_entry["outputs"]


def test_attempt_add_never_overwrites_an_input(root: Path, capsys) -> None:
    first = save_nist_file(capsys, b"first\n")
    second = save_nist_file(capsys, b"second\n")
    run(capsys, "attempt", "add", TASK, str(first), "Cu.eam")
    usage_error(capsys, "attempt", "add", TASK, str(second), "Cu.eam")
    assert (inputs(root) / "Cu.eam").read_bytes() == b"first\n"


@pytest.mark.parametrize("name", ["../escape.eam", "/tmp/escape.eam"])
def test_attempt_add_keeps_the_copy_inside_the_inputs(root: Path, capsys, name: str) -> None:
    bundle = save_nist_file(capsys, b"fixture\n")
    usage_error(capsys, "attempt", "add", TASK, str(bundle), name)
    assert not (tasks.attempt_folder(root, TASK, 1) / "escape.eam").exists()


# What a saved MP bundle says about itself


def test_mp_bundle_names_its_query_without_secrets(root: Path, capsys) -> None:
    bundle = save_mp(capsys, mp_response(("mp-149", SILICON)), "material_ids=mp-149", "api_key=x1")
    identifier = storage.verified_bundle(Path(bundle["bundle"]))["identifier"]
    assert "material_ids=mp-149" in identifier and "x1" not in identifier


def test_mp_bundle_notes_a_requested_id_that_did_not_come_back(root: Path, capsys) -> None:
    bundle = save_mp(capsys, mp_response(("mp-22862", ROCK_SALT)), "material_ids=mp-149")
    record = storage.verified_bundle(Path(bundle["bundle"]))
    assert (record["returned_ids"], record["requested_ids_not_returned"]) == (
        ["mp-22862"],
        ["mp-149"],
    )


def test_mp_bundle_counts_an_alpha_id_as_the_legacy_id_requested(root: Path, capsys) -> None:
    bundle = save_mp(capsys, mp_response(("mp-aaaaaaft", SILICON)), "material_ids=mp-149")
    record = storage.verified_bundle(Path(bundle["bundle"]))
    assert "requested_ids_not_returned" not in record


def test_mp_bundle_gives_the_legacy_form_of_each_alpha_id(root: Path, capsys) -> None:
    bundle = save_mp(capsys, mp_response(("mp-aaaaadtm", SILICON)), "material_ids=mp-2534")
    record = storage.verified_bundle(Path(bundle["bundle"]))
    assert record["legacy_ids"] == {"mp-aaaaadtm": "mp-2534"}


def test_prepare_takes_the_output_folder_after_the_options(
    root: Path, capsys, tmp_path_factory
) -> None:
    bundle = save_mp(capsys, mp_response(("mp-149", SILICON)), "material_ids=mp-149")["bundle"]
    output = tmp_path_factory.mktemp("prepared") / "vasp"
    run(capsys, "prepare", "vasp", bundle, "--record", "mp-149", str(output))
    assert (output / "POSCAR").is_file()


def test_prepare_leaves_a_contcars_velocities_behind(root: Path, capsys, tmp_path_factory) -> None:
    folder = tmp_path_factory.mktemp("run")
    relaxed = AseAtomsAdaptor.get_atoms(SILICON)
    relaxed.set_velocities(np.zeros((len(relaxed), 3)))  # VASP's CONTCAR carries this block
    write(folder / "CONTCAR", relaxed, format="vasp")
    run(
        capsys, "prepare", "vasp", str(folder / "CONTCAR"), str(folder / "vasp"), "--format", "vasp"
    )
    assert not read(folder / "vasp" / "POSCAR", format="vasp").has("momenta")
