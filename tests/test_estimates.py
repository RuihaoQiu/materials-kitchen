"""A chef's estimate is on record before the job runs, and the job's progress is kept beside it."""

import json
import subprocess
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import TASK, FakeCluster, job_script, kitchen, submit  # noqa: F401
from test_job_state import QueueCluster, status, submitted  # noqa: F401

from materials_kitchen import cli, compute, cooking, estimates, storage, task_view, tasks

COUNT_RUNS = "grep -rch --include=OUTCAR 'General timing' vasp"


class CountingCluster(QueueCluster):
    """Answers the chef's progress command with fixed output while the job is in `state`."""

    def __init__(self, state: str, output: str) -> None:
        super().__init__(state)
        self.output = output

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        if argv[0] == "ssh" and "General timing" in argv[-1]:
            self.commands.append(argv)
            return subprocess.CompletedProcess(argv, 0, self.output, "")
        return super().__call__(argv, **kwargs)


def estimate(root: Path, **options) -> dict:
    details = {"minutes": 2.0, "basis": "attempt 1 ran 90 s", "expect": "a0 near 4.04 A"}
    return estimates.record_estimate(root, TASK, 1, **(details | options))


def attempt_view(root: Path) -> dict:
    return task_view.view(root, TASK)["attempts"][0]


def preview(kitchen, **options) -> dict:  # noqa: F811
    root, inputs = kitchen
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        return cooking.preview(root, TASK, 1, job_script(inputs, **options))


def test_an_estimate_is_kept_with_its_basis_and_expected_result(storage_root, capsys) -> None:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK)
    words = ["attempt", "estimate", TASK, "--minutes", "2", "--basis", "scaled", "--expect", "4 A"]
    assert cli.main(words) == 0
    shown = attempt_view(root)["estimate"]
    assert (shown["minutes"], shown["basis"], shown["expect"]) == (2.0, "scaled", "4 A")


@pytest.mark.parametrize(
    "wrong",
    [{"minutes": 0}, {"basis": " "}, {"expect": ""}, {"steps": 13}, {"progress": COUNT_RUNS}],
)
def test_an_incomplete_estimate_is_refused(kitchen, wrong: dict) -> None:  # noqa: F811
    with pytest.raises(ValueError):
        estimate(kitchen[0], **wrong)


@pytest.mark.parametrize("command", ["rm -r vasp", "cat /etc/passwd", "grep -c x ../other/OUTCAR"])
def test_a_progress_command_may_only_read_the_run_folder(kitchen, command: str) -> None:  # noqa: F811
    with pytest.raises(ValueError):
        estimate(kitchen[0], steps=13, progress=command)


def test_progress_adds_up_the_count_of_every_file(submitted) -> None:  # noqa: F811
    estimate(submitted, steps=13, progress=COUNT_RUNS)
    status(submitted, CountingCluster("RUN", "1\n1\n0\n"))
    assert attempt_view(submitted)["status"]["done"] == 2


def test_a_job_that_prints_no_count_still_has_its_state(submitted) -> None:  # noqa: F811
    estimate(submitted, steps=13, progress=COUNT_RUNS)
    status(submitted, CountingCluster("RUN", ""))
    shown = attempt_view(submitted)["status"]
    assert (shown["state"], shown["done"]) == ("RUN", None)


def test_time_left_follows_the_jobs_own_pace(submitted) -> None:  # noqa: F811
    estimate(submitted, minutes=60, steps=4, progress=COUNT_RUNS)
    status(submitted, CountingCluster("RUN", "1\n"))  # 1 of 4 done after the 60 s LSF reports
    assert seconds_left(submitted) == pytest.approx(180, abs=1)


def test_time_left_follows_the_estimate_until_something_is_done(submitted) -> None:  # noqa: F811
    estimate(submitted, minutes=2)
    status(submitted, QueueCluster("RUN"))
    assert seconds_left(submitted) == pytest.approx(60, abs=1)


def seconds_left(root: Path) -> float:
    shown = attempt_view(root)
    checked, end = (
        datetime.fromisoformat(time)
        for time in (shown["status"]["checked_at"], shown["expected_end"])
    )
    return (end - checked).total_seconds()


@pytest.mark.parametrize(
    ("state", "stage"), [("PEND", "waiting"), ("RUN", "running"), ("DONE", "ended")]
)
def test_the_stage_follows_the_jobs_state(submitted, state: str, stage: str) -> None:  # noqa: F811
    status(submitted, QueueCluster(state))
    assert task_view.view(submitted, TASK)["stage"] == stage


def test_a_job_that_ended_badly_is_a_problem(submitted) -> None:  # noqa: F811
    status(submitted, QueueCluster("EXIT"))
    problems = task_view.view(submitted, TASK)["problems"]
    assert [(p["attempt"], "EXIT" in p["text"]) for p in problems] == [(1, True)]


def test_a_job_the_chef_cancelled_is_not_a_problem(submitted) -> None:  # noqa: F811
    tasks.record(submitted, TASK, 1, "cancel")
    status(submitted, QueueCluster("EXIT"))
    assert task_view.view(submitted, TASK)["problems"] == []


def test_a_failed_scheduler_read_keeps_the_last_known_state(submitted) -> None:  # noqa: F811
    status(submitted, QueueCluster("RUN"))
    status(submitted, QueueCluster("timed out"), wait_minutes=1)
    assert attempt_view(submitted)["status"]["state"] == "RUN"


def test_a_preview_keeps_the_queues_it_saw(kitchen) -> None:  # noqa: F811
    preview(kitchen)
    seen = attempt_view(kitchen[0])["preview"]
    assert [(row["queue"], row["free_cores"]) for row in seen["queues"]] == [
        ("v3-64", 4148),
        ("short", 40),
    ]


def test_a_preview_without_an_estimate_says_so(kitchen) -> None:  # noqa: F811
    assert any("estimate" in warning for warning in preview(kitchen)["warnings"])


def test_a_preview_warns_when_the_job_may_outlast_its_wall_time(kitchen) -> None:  # noqa: F811
    estimate(kitchen[0], minutes=100000)
    assert any("wall time is under" in warning for warning in preview(kitchen)["warnings"])


def test_a_record_is_replaced_whole(tmp_path: Path) -> None:
    # The live page reads records while chefs write them.
    path = tmp_path / "record.json"
    storage.write_json(path, {"state": "PEND"})
    with path.open(encoding="utf-8") as reader:
        storage.write_json(path, {"state": "RUN"})
        assert json.load(reader) == {"state": "PEND"}
