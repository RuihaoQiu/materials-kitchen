"""Commands take a task's files by their path inside the task, and act on the attempt it names."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import TASK, FakeCluster, job_script, kitchen  # noqa: F401 (kitchen is a fixture)

from materials_kitchen import attempts, cli, compute, tasks

SCRIPT = "attempts/1/inputs/vasp/job.lsf"


@pytest.fixture
def two_attempts(kitchen, monkeypatch: pytest.MonkeyPatch, tmp_path_factory) -> Path:  # noqa: F811
    """Attempt 1 asks for 1 hour, its recook attempt 2 for 3; the shell is outside the task."""
    root, inputs = kitchen
    os.environ["MATERIALS_STORAGE_ROOT"] = str(root)
    job_script(inputs, wall="1:00")
    attempts.recook(root, TASK, change="longer wall time", reason="fixture")
    job_script(tasks.attempt_folder(root, TASK, 2) / "inputs" / "vasp", wall="3:00")
    monkeypatch.chdir(tmp_path_factory.mktemp("elsewhere"))
    return root


def run(capsys: pytest.CaptureFixture, *arguments: str) -> dict:
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        assert cli.main(list(arguments)) == 0
    return json.loads(capsys.readouterr().out)


def test_preview_reads_the_attempt_its_script_path_names(two_attempts, capsys) -> None:
    assert run(capsys, "preview", TASK, SCRIPT)["wall_minutes"] == 60


def test_submit_sends_the_attempt_its_script_path_names(two_attempts, capsys) -> None:
    assert run(capsys, "submit", TASK, SCRIPT, "--potcar-set", "potpaw_PBE")["attempt"] == 1


def test_submit_refuses_a_script_from_another_attempt_than_asked(two_attempts, capsys) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["submit", TASK, SCRIPT, "--attempt", "2", "--potcar-set", "potpaw_PBE"])
    error = capsys.readouterr().err
    assert stopped.value.code == cli.USAGE_ERROR and "attempt 2's inputs" in error


def test_record_takes_a_path_inside_the_task(two_attempts, capsys) -> None:
    recorded = run(capsys, "attempt", "record", TASK, "plan.md")["recorded"]
    assert [Path(item["path"]).name for item in recorded] == ["plan.md"]


def test_record_files_against_the_attempt_their_path_names(two_attempts, capsys) -> None:
    assert run(capsys, "attempt", "record", TASK, SCRIPT)["attempt"] == 1


def test_record_refuses_paths_from_two_attempts_without_one_named(two_attempts, capsys) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["attempt", "record", TASK, SCRIPT, "attempts/2/inputs/vasp/job.lsf"])
    error = capsys.readouterr().err
    assert stopped.value.code == cli.USAGE_ERROR and "--attempt" in error


def test_record_links_a_reference_file_from_another_task(two_attempts, capsys) -> None:
    tasks.create_task(two_attempts, "reference")
    data = tasks.task_folder(two_attempts, "reference") / "code" / "eos_points.dat"
    data.write_text("16.48 -3.745\n")
    recorded = run(
        capsys, "attempt", "record", TASK, "--from-task", "reference", "code/eos_points.dat"
    )
    entry = tasks.ledger_entries(two_attempts, TASK)[-1]
    assert (entry["arguments"], recorded["recorded"][0]["path"]) == (
        {"from_task": "reference"},
        "tasks/reference/code/eos_points.dat",
    )


def test_record_from_another_task_refuses_a_path_outside_it(two_attempts, capsys) -> None:
    tasks.create_task(two_attempts, "reference")
    with pytest.raises(SystemExit):
        cli.main(["attempt", "record", TASK, "--from-task", "reference", "../demo/plan.md"])
    assert "outside task reference" in capsys.readouterr().err
