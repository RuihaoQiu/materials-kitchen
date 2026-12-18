"""Each attempt's outcome and the resources its job actually used are kept on record."""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import TASK, FakeCluster, kitchen, submit  # noqa: F401 (kitchen is a fixture)

from materials_kitchen import cli, compute, cooking, storage, tasks

# The tail of a real LSF job report (si-lattice-pbe attempt 3), as written to %J.out.
LSF_REPORT = """Successfully completed.

Resource usage summary:

    CPU time :                                   94.00 sec.
    Max Memory :                                 42 MB
    Average Memory :                             36.33 MB
    Run time :                                   15 sec.
    Turnaround time :                            19 sec.
"""


class ReportingCluster(FakeCluster):
    """Answers like FakeCluster, and hands back an LSF report for any collected .out file."""

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        result = super().__call__(argv, **kwargs)
        if argv[0] == "scp" and argv[-1].endswith(".out"):
            Path(argv[-1]).write_text(LSF_REPORT)
        return result


def collect(root: Path, *names: str) -> None:
    with patch.object(compute.subprocess, "run", side_effect=ReportingCluster()):
        cooking.collect(root, TASK, 1, list(names))


def usage_entries(root: Path) -> list[dict]:
    return [entry for entry in tasks.ledger_entries(root, TASK) if entry["action"] == "usage"]


# Resource use, read from the scheduler's own job report


def test_collecting_the_job_report_records_what_the_job_used(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)  # 24 cores for 2 h: 48 core-hours requested
    collect(root, "vasp/4242.out")
    used = usage_entries(root)[0]["result"]
    assert (used["run_seconds"], used["core_hours_used"], used["core_hours_requested"]) == (
        15,
        0.1,
        48,
    )


def test_usage_keeps_cpu_time_and_peak_memory(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    collect(root, "vasp/4242.out")
    used = usage_entries(root)[0]["result"]
    assert (used["cpu_seconds"], used["max_memory"]) == (94.0, "42 MB")


def test_collecting_other_files_records_no_usage(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    collect(root, "vasp/OUTCAR")
    assert usage_entries(root) == []


# The chef's verdict on an attempt


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK)
    return root


def run(capsys: pytest.CaptureFixture, *arguments: str) -> dict:
    assert cli.main(list(arguments)) == 0
    return json.loads(capsys.readouterr().out)


def outcome(capsys: pytest.CaptureFixture, verdict: str, note: str) -> dict:
    return run(capsys, "attempt", "outcome", TASK, verdict, "--note", note)


def test_outcome_shows_in_the_task_summary(root: Path, capsys) -> None:
    outcome(capsys, "passed", "a = 5.469 A, criteria 1-7 met")
    attempt = run(capsys, "task", "show", TASK)["attempts"][0]
    assert attempt["outcome"]["verdict"] == "passed"


def test_outcome_is_logged_with_its_note(root: Path, capsys) -> None:
    outcome(capsys, "failed", "NELM reached at ionic step 12")
    entry = tasks.ledger_entries(root, TASK)[-1]
    assert (entry["action"], entry["result"]) == (
        "outcome",
        {"verdict": "failed", "note": "NELM reached at ionic step 12"},
    )


def test_a_later_outcome_replaces_the_shown_one_and_keeps_the_earlier(root: Path, capsys) -> None:
    outcome(capsys, "passed", "first look")
    outcome(capsys, "failed", "review found an unconverged k-mesh")
    record = json.loads((tasks.attempt_folder(root, TASK, 1) / tasks.ATTEMPT_RECORD).read_text())
    assert [item["verdict"] for item in record["outcomes"]] == ["passed", "failed"]


@pytest.mark.parametrize(
    "arguments", [("maybe", "--note", "x"), ("passed",), ("passed", "--note", " ")]
)
def test_outcome_needs_a_verdict_and_a_note(root: Path, capsys, arguments: tuple[str, ...]) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["attempt", "outcome", TASK, *arguments])
    assert stopped.value.code == cli.USAGE_ERROR


def test_task_summary_shows_each_attempts_usage(kitchen, capsys) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    collect(root, "vasp/4242.out")
    attempt = tasks.summary(root, TASK)["attempts"][0]
    assert attempt["usage"]["core_hours_used"] == 0.1


class LateReportCluster(ReportingCluster):
    """LSF writes the job report a moment after the job ends; collected too soon, it is empty."""

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        result = super().__call__(argv, **kwargs)
        if argv[0] == "scp" and argv[-1].endswith(".out"):
            Path(argv[-1]).write_text("")
        return result


class MissingFileCluster(ReportingCluster):
    """A run folder without the named file: scp says so and copies nothing."""

    def __init__(self, missing: str) -> None:
        super().__init__()
        self.missing = missing

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        if argv[0] == "scp" and argv[-2].endswith(self.missing):
            self.commands.append(argv)
            error = f"scp: {argv[-2].split(':', 1)[1]}: No such file or directory\n"
            return subprocess.CompletedProcess(argv, 1, "", error)
        return super().__call__(argv, **kwargs)


def test_an_empty_job_report_asks_to_collect_it_again(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    with patch.object(compute.subprocess, "run", side_effect=LateReportCluster()):
        result = cooking.collect(root, TASK, 1, ["vasp/4242.out"])
    assert any("collect it again" in warning for warning in result["warnings"])


def test_a_missing_file_does_not_stop_the_job_report_being_registered(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    with patch.object(compute.subprocess, "run", side_effect=MissingFileCluster("vasp/CONTCAR")):
        cooking.collect(root, TASK, 1, ["vasp/CONTCAR", "vasp/4242.out"])
    assert usage_entries(root)[0]["result"]["core_hours_used"] == 0.1


def test_collect_lists_the_files_it_could_not_find(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    with patch.object(compute.subprocess, "run", side_effect=MissingFileCluster("vasp/CONTCAR")):
        result = cooking.collect(root, TASK, 1, ["vasp/CONTCAR", "vasp/OUTCAR"])
    assert (result["missing"], len(result["collected"])) == (["vasp/CONTCAR"], 1)


def test_collect_refuses_when_no_named_file_exists(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    with patch.object(compute.subprocess, "run", side_effect=MissingFileCluster("vasp/CONTCAR")):
        with pytest.raises(ValueError, match="vasp/CONTCAR"):
            cooking.collect(root, TASK, 1, ["vasp/CONTCAR"])
