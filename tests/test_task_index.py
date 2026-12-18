"""One row of facts per task: chef, stage, latest verdict and cost."""

import json
from pathlib import Path

import pytest

from materials_kitchen import attempts, cli, storage, task_index, tasks

TASK = "al-eos"


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK, goal="Bulk modulus of fcc Al with PBE")
    attempts.recook(root, TASK, change="ENCUT 520", reason="stress")
    return root


def record_job(root: Path, attempt: int, core_hours_used: float | None) -> None:
    arguments = {"core_hours": 8.0}
    tasks.record(root, TASK, attempt, "submit", arguments=arguments, result={"job_id": "1"})
    if core_hours_used is not None:
        usage = {"core_hours_used": core_hours_used}
        tasks.record(root, TASK, attempt, "usage", result=usage)


def row(root: Path) -> dict:
    return task_index.task_rows(root, [TASK])[0]


def test_the_verdict_is_that_of_the_latest_judged_attempt(root: Path) -> None:
    for attempt, verdict in ((1, "failed"), (2, "passed"), (1, "failed")):
        attempts.record_outcome(root, TASK, attempt, verdict, f"attempt {attempt}")
    assert row(root)["outcome"] == {"attempt": 2, "verdict": "passed", "note": "attempt 2"}


def test_the_cost_is_summed_and_jobs_without_a_report_are_counted(root: Path) -> None:
    record_job(root, 1, core_hours_used=1.5)
    record_job(root, 2, core_hours_used=None)
    shown = row(root)
    assert (shown["jobs"], shown["core_hours_used"], shown["jobs_without_usage"]) == (2, 1.5, 1)


def test_the_chef_is_the_one_named_in_the_plan(root: Path) -> None:
    before = row(root)["chef"]
    plan = tasks.task_folder(root, TASK) / "plan.md"
    plan.write_text("Chef: dft-chef\n\n# Plan\n", encoding="utf-8")
    assert (before, row(root)["chef"]) == (None, "dft-chef")


def test_the_command_lists_every_task_and_says_where_they_are(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tasks.create_task(root, "cu-vacancy")
    assert cli.main(["task", "list"]) == 0
    shown = json.loads(capsys.readouterr().out)
    names = {row["task"] for row in shown["tasks"]}
    assert (shown["folder"], names) == (str(root / "tasks"), {TASK, "cu-vacancy"})


def test_only_the_named_tasks_are_listed(root: Path) -> None:
    tasks.create_task(root, "cu-vacancy")
    assert [row["task"] for row in task_index.task_rows(root, ["cu-vacancy"])] == ["cu-vacancy"]


def test_an_unknown_task_is_an_error_not_an_empty_list(root: Path) -> None:
    with pytest.raises(ValueError, match="al-eoss"):
        task_index.task_rows(root, ["al-eoss"])
