"""A chef's result on record: key numbers, checks against limits, plots and how they were made."""

import copy
import json
from pathlib import Path

import pytest

from materials_kitchen import attempts, cli, storage, task_view, tasks

TASK = "result-fixture"
RESULT = {
    "method": "Third-order Birch-Murnaghan fit to 9 static energies",
    "scripts": ["code/fit.py"],
    "values": [
        {"name": "a0", "value": 4.0396, "unit": "Å", "uncertainty": 0.0002},
        {
            "name": "B0",
            "value": 77.8,
            "unit": "GPa",
            "reference": {"value": 77.1, "source": "MP mp-134"},
        },
    ],
    "checks": [{"name": "k-mesh", "value": 0.12, "limit": "<= 0.5", "unit": "meV", "passed": True}],
    "plots": [
        {
            "title": "Energy against volume",
            "x": "Volume (Å³/atom)",
            "y": "Energy (eV/atom)",
            "series": [
                {"name": "VASP", "points": [[15.5, -3.728], [16.5, -3.745]]},
                {"name": "Fit", "style": "line", "points": [[15.5, -3.728], None, [16.5, -3.745]]},
            ],
        }
    ],
}


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    folder = tasks.create_task(root, TASK)
    (folder / "code").mkdir(exist_ok=True)
    (folder / "code" / "fit.py").write_text("fit()\n")
    return root


def save(root: Path, text: str) -> int:
    path = tasks.task_folder(root, TASK) / "code" / "result.json"
    path.write_text(text, encoding="utf-8")
    return cli.main(["attempt", "result", TASK, str(path)])


def changed(path: list, value: object) -> str:
    """The fixture as JSON, with the part at `path` replaced."""
    result = copy.deepcopy(RESULT)
    part = result
    for key in path[:-1]:
        part = part[key]
    part[path[-1]] = value
    return json.dumps(result)


def test_a_saved_result_is_shown_with_its_attempt(root: Path, capsys) -> None:
    save(root, json.dumps(RESULT))
    assert task_view.view(root, TASK)["attempts"][0]["result"] == RESULT


def test_a_saved_result_stays_as_it_was_when_the_chefs_file_changes(root: Path, capsys) -> None:
    save(root, json.dumps(RESULT))
    (tasks.task_folder(root, TASK) / "code" / "result.json").write_text("{}")
    assert task_view.view(root, TASK)["attempts"][0]["result"] == RESULT


def test_the_ledger_names_the_result_and_its_scripts_with_checksums(root: Path, capsys) -> None:
    save(root, json.dumps(RESULT))
    entry = tasks.ledger_entries(root, TASK)[-1]
    names = [Path(record["path"]).name for record in entry["inputs"]]
    assert (entry["action"], names) == ("result", ["result.json", "fit.py"])


@pytest.mark.parametrize(
    ("path", "value", "named"),
    [
        (["method"], "", "method"),
        (["values"], [], "values"),
        (["values", 0, "value"], "4.04", "values[0].value"),
        (["values", 0, "value"], float("nan"), "NaN"),
        (["values", 0, "unit"], None, "values[0].unit"),
        (["values", 1, "reference"], {"value": 77.1}, "values[1].reference.source"),
        (["checks", 0, "passed"], "yes", "checks[0].passed"),
        (["plots", 0, "series", 0, "points"], [[1, "a"]], "plots[0].series[0].points"),
        (["plots", 0, "series", 0, "style"], "bars", "plots[0].series[0].style"),
        (["plots", 0, "series"], [RESULT["plots"][0]["series"][0]] * 4, "plots[0].series"),
        (["values", 0, "units"], "Å", "units"),
        (["scripts"], ["code/missing.py"], "missing.py"),
        (["scripts"], ["../../secret.py"], "secret.py"),
    ],
)
def test_a_wrong_part_is_refused_by_name(root: Path, capsys, path, value, named) -> None:
    with pytest.raises(SystemExit):
        save(root, changed(path, value))
    assert named in capsys.readouterr().err


def test_an_analysis_script_can_be_read(root: Path, capsys) -> None:
    save(root, json.dumps(RESULT))
    assert task_view.file_text(root, TASK, 1, "scripts", "code/fit.py")["text"] == "fit()\n"


def test_only_the_results_own_scripts_can_be_read(root: Path, capsys) -> None:
    save(root, json.dumps(RESULT))
    with pytest.raises(ValueError):
        task_view.file_text(root, TASK, 1, "scripts", "ledger.jsonl")


def test_saving_a_result_puts_the_task_in_the_analysis_stage(root: Path, capsys) -> None:
    save(root, json.dumps(RESULT))
    assert task_view.view(root, TASK)["stage"] == "analysing"


def test_a_result_added_after_the_verdict_does_not_reopen_the_task(root: Path, capsys) -> None:
    attempts.record_outcome(root, TASK, 1, "passed", "all criteria met")
    save(root, json.dumps(RESULT))
    assert task_view.view(root, TASK)["stage"] == "judged"


PENDING_CHECK = {
    "name": "MACE against DFT on the 12 candidates",
    "value": None,
    "limit": "MAE <= 50",
    "unit": "meV/atom",
    "passed": None,
}


def test_a_check_waiting_on_another_task_can_be_pending(root: Path, capsys) -> None:
    save(root, changed(["checks"], [PENDING_CHECK]))
    shown = task_view.view(root, TASK)["attempts"][0]["result"]["checks"]
    assert shown[0]["passed"] is None


def test_a_check_with_a_verdict_needs_its_value(root: Path, capsys) -> None:
    with pytest.raises(SystemExit):
        save(root, changed(["checks"], [PENDING_CHECK | {"passed": True}]))
    assert "checks[0].value" in capsys.readouterr().err
