"""Recooking: a new attempt starts from its parent's inputs, and attempts can be compared."""

import json
from pathlib import Path

import pytest

from materials_kitchen import cli, storage, tasks

TASK = "recook-fixture"
INCAR = "ENCUT = 520\nISIF = 3\n"
POSCAR = "parent POSCAR\n"
CONTCAR = "relaxed CONTCAR\n"


@pytest.fixture
def root(storage_root: Path) -> Path:
    """A task whose attempt 1 has VASP inputs and a collected CONTCAR."""
    root = storage.ensure_layout()
    tasks.create_task(root, TASK)
    attempt = tasks.attempt_folder(root, TASK, 1)
    (attempt / "inputs" / "vasp").mkdir()
    (attempt / "inputs" / "vasp" / "INCAR").write_text(INCAR)
    (attempt / "inputs" / "vasp" / "POSCAR").write_text(POSCAR)
    (attempt / "outputs" / "vasp").mkdir()
    (attempt / "outputs" / "vasp" / "CONTCAR").write_text(CONTCAR)
    return root


def run(capsys: pytest.CaptureFixture, *arguments: str) -> dict:
    assert cli.main(list(arguments)) == 0
    return json.loads(capsys.readouterr().out)


def usage_error(capsys: pytest.CaptureFixture, *arguments: str) -> str:
    with pytest.raises(SystemExit) as stopped:
        cli.main(list(arguments))
    assert stopped.value.code == cli.USAGE_ERROR
    return capsys.readouterr().err


def recook(capsys: pytest.CaptureFixture, *options: str) -> dict:
    return run(capsys, "attempt", "new", TASK, "--change", "c", "--reason", "r", *options)


def inputs(root: Path, attempt: int) -> Path:
    return tasks.attempt_folder(root, TASK, attempt) / "inputs"


# Starting from the parent's inputs


def test_recook_starts_from_a_copy_of_the_parent_inputs(root: Path, capsys) -> None:
    recook(capsys)
    assert (inputs(root, 2) / "vasp" / "INCAR").read_text() == INCAR


def test_recook_links_each_copied_input_to_the_parent_file(root: Path, capsys) -> None:
    recook(capsys)
    entry = tasks.ledger_entries(root, TASK)[-1]
    parents = [(Path(item["path"]).name, item["sha256"]) for item in entry["inputs"]]
    copies = [(Path(item["path"]).name, item["sha256"]) for item in entry["outputs"]]
    assert parents == copies == [("INCAR", parents[0][1]), ("POSCAR", parents[1][1])]
    assert all("attempts/1/inputs/" in item["path"] for item in entry["inputs"])


def test_recook_can_start_empty(root: Path, capsys) -> None:
    recook(capsys, "--empty")
    assert list(inputs(root, 2).iterdir()) == []


def test_recook_uses_a_parent_output_as_an_input(root: Path, capsys) -> None:
    recook(capsys, "--use", "vasp/POSCAR=vasp/CONTCAR")
    assert (inputs(root, 2) / "vasp" / "POSCAR").read_text() == CONTCAR


def test_recook_links_the_used_output_in_the_ledger(root: Path, capsys) -> None:
    recook(capsys, "--use", "vasp/POSCAR=vasp/CONTCAR")
    entry = tasks.ledger_entries(root, TASK)[-1]
    assert entry["inputs"][0]["path"].endswith("attempts/1/outputs/vasp/CONTCAR")
    assert entry["outputs"][0]["path"].endswith("attempts/2/inputs/vasp/POSCAR")


@pytest.mark.parametrize(
    "use",
    ["vasp/POSCAR=vasp/WAVECAR", "../POSCAR=vasp/CONTCAR", "vasp/POSCAR=../inputs/vasp/INCAR", "x"],
)
def test_recook_refuses_a_bad_use_before_making_an_attempt(root: Path, capsys, use: str) -> None:
    usage_error(capsys, "attempt", "new", TASK, "--change", "c", "--reason", "r", "--use", use)
    assert tasks.attempt_numbers(root, TASK) == [1]


# Correcting an attempt's description


def test_correct_replaces_the_change_and_keeps_the_original(root: Path, capsys) -> None:
    recook(capsys)
    run(capsys, "attempt", "correct", TASK, "--attempt", "2", "--change", "job -W 0:05")
    record = json.loads((tasks.attempt_folder(root, TASK, 2) / tasks.ATTEMPT_RECORD).read_text())
    assert (record["change"], record["corrections"][0]["change"]) == ("job -W 0:05", "c")


def test_correct_appends_to_the_ledger_without_rewriting_it(root: Path, capsys) -> None:
    recook(capsys)
    ledger = tasks.task_folder(root, TASK) / tasks.LEDGER
    before = ledger.read_text()
    run(capsys, "attempt", "correct", TASK, "--attempt", "2", "--reason", "clearer")
    assert (
        ledger.read_text().startswith(before)
        and tasks.ledger_entries(root, TASK)[-1]["action"] == "correct"
    )


def test_correct_needs_something_to_correct(root: Path, capsys) -> None:
    usage_error(capsys, "attempt", "correct", TASK, "--attempt", "1")


# Comparing two attempts


def test_compare_shows_the_changed_line_of_an_input(root: Path, capsys) -> None:
    recook(capsys)
    (inputs(root, 2) / "vasp" / "INCAR").write_text("ENCUT = 600\nISIF = 3\n")
    changed = run(capsys, "attempt", "compare", TASK, "1", "2")["inputs"]["changed"]
    assert changed == [{"path": "vasp/INCAR", "diff": ["-ENCUT = 520", "+ENCUT = 600"]}]


def test_compare_lists_files_only_one_attempt_has(root: Path, capsys) -> None:
    recook(capsys)
    (inputs(root, 2) / "vasp" / "KPOINTS").write_text("Gamma\n")
    (inputs(root, 2) / "vasp" / "POSCAR").unlink()
    result = run(capsys, "attempt", "compare", TASK, "1", "2")["inputs"]
    assert (result["only_in_1"], result["only_in_2"]) == (["vasp/POSCAR"], ["vasp/KPOINTS"])


def test_compare_lists_outputs_by_checksum(root: Path, capsys) -> None:
    recook(capsys)
    (tasks.attempt_folder(root, TASK, 2) / "outputs" / "vasp").mkdir()
    (tasks.attempt_folder(root, TASK, 2) / "outputs" / "vasp" / "CONTCAR").write_text("other\n")
    outputs = run(capsys, "attempt", "compare", TASK, "1", "2")["outputs"]
    assert outputs["changed"] == [{"path": "vasp/CONTCAR"}]
