"""A job's state is a field of its own, a chef can wait for it to end, and previews show use."""

import subprocess
from unittest.mock import patch

import pytest
from test_cooking import JOB_ID, TASK, FakeCluster, job_script, kitchen, submit  # noqa: F401
from test_outcomes import collect

from materials_kitchen import compute, cooking

# A state for QueueCluster: that bjobs call takes longer than MK's read limit.
TIMED_OUT = "timed out"


class QueueCluster(FakeCluster):
    """Reports the job in each of `states` in turn, one per bjobs call, then the last forever."""

    def __init__(self, *states: str) -> None:
        super().__init__()
        self.states = list(states)

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        if argv[0] == "ssh" and "bjobs" in argv[-1]:
            self.commands.append(argv)
            state = self.states.pop(0) if len(self.states) > 1 else self.states[0]
            if state == TIMED_OUT:
                raise subprocess.TimeoutExpired(argv, 15)
            rows = f"{JOB_ID}|{state}|60 second(s)\n" if state else ""
            return subprocess.CompletedProcess(argv, 0, rows, "")
        return super().__call__(argv, **kwargs)


def status(root, cluster: FakeCluster, **options) -> dict:
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        with patch.object(cooking.time, "sleep") as slept:
            result = cooking.status(root, TASK, 1, **options)
    return result | {"slept": slept.call_count}


@pytest.fixture
def submitted(kitchen):  # noqa: F811
    submit(kitchen)
    return kitchen[0]


def test_the_jobs_state_is_its_own_field(submitted) -> None:
    assert status(submitted, QueueCluster("RUN"))["state"] == "RUN"


def test_a_job_the_scheduler_has_forgotten_has_no_state(submitted) -> None:
    assert status(submitted, QueueCluster(""))["state"] is None


def test_waiting_polls_until_the_job_has_ended(submitted) -> None:
    result = status(submitted, QueueCluster("PEND", "RUN", "DONE"), wait_minutes=10)
    assert (result["state"], result["slept"]) == ("DONE", 2)


def test_waiting_asks_again_when_one_scheduler_read_times_out(submitted) -> None:
    result = status(submitted, QueueCluster("RUN", TIMED_OUT, "DONE"), wait_minutes=10)
    assert (result["state"], result["ended"]) == ("DONE", True)


def test_a_wait_that_ends_on_a_failed_read_does_not_claim_the_job_ended(submitted) -> None:
    assert status(submitted, QueueCluster(TIMED_OUT), wait_minutes=1)["ended"] is False


def test_waiting_stops_at_its_limit_and_says_the_job_has_not_ended(submitted) -> None:
    limit = 1
    result = status(submitted, QueueCluster("RUN"), wait_minutes=limit)
    expected_polls = limit * cooking.SECONDS_PER_MINUTE // cooking.WAIT_POLL_SECONDS
    assert (result["state"], result["slept"], result["ended"]) == ("RUN", expected_polls, False)


def test_preview_shows_the_core_hours_the_task_has_used_so_far(kitchen) -> None:  # noqa: F811
    root, inputs = kitchen
    submit(kitchen)
    collect(root, "vasp/4242.out")  # an LSF report: 15 s on the 24 cores requested
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        preview = cooking.preview(root, TASK, 1, job_script(inputs))
    assert preview["task_core_hours_used"] == pytest.approx(24 * 15 / 3600, abs=1e-3)


def preview_after_submitting(kitchen) -> dict:  # noqa: F811
    root, inputs = kitchen
    submit(kitchen)  # 24 cores for 2 h
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        return cooking.preview(root, TASK, 1, job_script(inputs))


def test_preview_shows_the_core_hours_the_task_has_requested(kitchen) -> None:  # noqa: F811
    assert preview_after_submitting(kitchen)["task_core_hours_requested"] == 48


def test_preview_names_jobs_whose_use_is_not_counted_yet(kitchen) -> None:  # noqa: F811
    assert preview_after_submitting(kitchen)["jobs_without_usage"] == [
        {"attempt": 1, "job_id": JOB_ID, "core_hours_requested": 48}
    ]
