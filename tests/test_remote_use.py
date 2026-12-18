"""A recook can take a parent's output where it lies on the cluster, without the round trip."""

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import JOB_ID, REMOTE_ROOT, TASK, FakeCluster, job_script, kitchen, submit  # noqa: F401

from materials_kitchen import attempts, cli, compute, cooking, tasks

PARENT_RUN = f"{REMOTE_ROOT}/runs/{TASK}/attempt-1"
CHILD_RUN = f"{REMOTE_ROOT}/runs/{TASK}/attempt-2"
CHGCAR_SHA = "c0ffee" * 10 + "abcd"
USE = "vasp/CHGCAR=vasp/CHGCAR"


class FinishedCluster(FakeCluster):
    """Answers like FakeCluster, with the parent's job in a given state and the copy checksummed."""

    def __init__(self, state: str = "DONE") -> None:
        super().__init__()
        self.state = state

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        line = argv[-1]
        if argv[0] == "ssh" and "bjobs" in line:
            self.commands.append(argv)
            jobs = f"{JOB_ID}|{self.state}|60\n" if self.state else ""  # "": LSF forgot the job
            return subprocess.CompletedProcess(argv, 0, jobs, "")
        if argv[0] == "ssh" and " cp " in line:
            self.commands.append(argv)
            return subprocess.CompletedProcess(argv, 0, f"{CHGCAR_SHA}  vasp/CHGCAR\n", "")
        return super().__call__(argv, **kwargs)


@pytest.fixture
def child(kitchen) -> Path:  # noqa: F811
    """Attempt 1 submitted; attempt 2 recooked from it, taking its CHGCAR on the cluster."""
    root, inputs = kitchen
    submit(kitchen)
    attempts.recook(root, TASK, change="bands", reason="fixture", remote_uses=(USE,))
    job_script(tasks.attempt_folder(root, TASK, 2) / "inputs" / "vasp")
    return root


def submit_child(root: Path, cluster: FakeCluster | None = None) -> FakeCluster:
    cluster = cluster or FinishedCluster()
    script = tasks.attempt_folder(root, TASK, 2) / "inputs" / "vasp" / "job.lsf"
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        cooking.submit(root, TASK, 2, script, potcar_set="potpaw_PBE")
    return cluster


def test_submit_copies_the_parents_output_on_the_cluster(child) -> None:
    lines = submit_child(child).remote_lines()
    assert f"cp {PARENT_RUN}/vasp/CHGCAR {CHILD_RUN}/vasp/CHGCAR && sha256sum vasp/CHGCAR" in [
        line.split(" && ", 1)[1] for line in lines if line.startswith(f"cd {CHILD_RUN} && ")
    ]


def test_the_submit_entry_records_where_the_input_came_from_and_its_checksum(child) -> None:
    submit_child(child)
    entry = tasks.ledger_entries(child, TASK)[-1]
    assert entry["result"]["remote_inputs"] == [
        {"input": "vasp/CHGCAR", "from_attempt": 1, "output": "vasp/CHGCAR", "sha256": CHGCAR_SHA}
    ]


def test_the_recook_records_the_planned_use_without_copying_anything(child) -> None:
    inputs = tasks.attempt_folder(child, TASK, 2) / "inputs"
    entry = next(e for e in tasks.ledger_entries(child, TASK) if e["action"] == "use-remote")
    assert (entry["attempt"], (inputs / "vasp" / "CHGCAR").exists()) == (2, False)


@pytest.mark.parametrize("state", ["PEND", "RUN"])
def test_a_parent_still_queued_or_running_stops_the_submit_before_the_cluster_changes(
    child, state: str
) -> None:
    cluster = FinishedCluster(state)
    with pytest.raises(ValueError, match="attempt 1"):
        submit_child(child, cluster)
    assert not any("mkdir" in line for line in cluster.remote_lines())


def test_a_local_input_of_the_same_name_is_refused_before_the_cluster(child) -> None:
    (tasks.attempt_folder(child, TASK, 2) / "inputs" / "vasp" / "CHGCAR").write_text("local\n")
    cluster = FinishedCluster()
    with pytest.raises(ValueError, match="vasp/CHGCAR"):
        submit_child(child, cluster)
    assert cluster.commands == []


def test_a_parent_never_submitted_has_nothing_to_reuse(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    with pytest.raises(ValueError, match="not been submitted"):
        attempts.recook(root, TASK, change="bands", reason="fixture", remote_uses=(USE,))
    assert tasks.attempt_numbers(root, TASK) == [1]


@pytest.mark.parametrize("use", ["vasp/CHGCAR", "../x=vasp/CHGCAR", "vasp/CHGCAR=/etc/passwd"])
def test_a_use_that_is_not_two_paths_inside_the_attempt_is_refused(kitchen, use: str) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    with pytest.raises(ValueError):
        attempts.recook(root, TASK, change="bands", reason="fixture", remote_uses=(use,))
    assert tasks.attempt_numbers(root, TASK) == [1]


def test_the_command_line_takes_use_remote(kitchen, capsys) -> None:  # noqa: F811
    root, _ = kitchen
    os.environ["MATERIALS_STORAGE_ROOT"] = str(root)
    submit(kitchen)
    arguments = ["attempt", "new", TASK, "--change", "bands", "--reason", "fixture"]
    assert cli.main([*arguments, "--use-remote", USE]) == 0
    record = tasks.attempt_folder(root, TASK, 2) / tasks.ATTEMPT_RECORD
    assert json.loads(record.read_text())["remote_uses"] == [
        {"input": "vasp/CHGCAR", "output": "vasp/CHGCAR", "from_attempt": 1}
    ]


def test_a_parent_job_the_scheduler_has_forgotten_counts_as_ended(child) -> None:
    submit_child(child, FinishedCluster(state=""))
    assert (
        tasks.ledger_entries(child, TASK)[-1]["result"]["remote_inputs"][0]["sha256"] == CHGCAR_SHA
    )


def test_a_reused_file_that_was_itself_reused_keeps_its_origin(child) -> None:
    submit_child(child)
    attempts.recook(child, TASK, change="more bands", reason="fixture", remote_uses=(USE,))
    job_script(tasks.attempt_folder(child, TASK, 3) / "inputs" / "vasp")
    script = tasks.attempt_folder(child, TASK, 3) / "inputs" / "vasp" / "job.lsf"
    with patch.object(compute.subprocess, "run", side_effect=FinishedCluster()):
        cooking.submit(child, TASK, 3, script, potcar_set="potpaw_PBE")
    used = tasks.ledger_entries(child, TASK)[-1]["result"]["remote_inputs"][0]
    assert (used["from_attempt"], used["origin_attempt"]) == (2, 1)


class MissingSourceCluster(FinishedCluster):
    """Answers like FinishedCluster, but the parent's run folder lacks the file to reuse."""

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        if argv[0] == "ssh" and argv[-1].startswith("test -f"):
            self.commands.append(argv)
            return subprocess.CompletedProcess(argv, 1, "", "")
        return super().__call__(argv, **kwargs)


def remote_uses_of(root: Path, attempt: int) -> list[dict]:
    record = tasks.attempt_folder(root, TASK, attempt) / tasks.ATTEMPT_RECORD
    return json.loads(record.read_text()).get("remote_uses", [])


def test_a_recook_keeps_the_parents_remote_inputs_like_its_other_inputs(child) -> None:
    attempts.recook(child, TASK, change="denser path", reason="fixture")
    assert remote_uses_of(child, 3) == remote_uses_of(child, 2)


def test_a_use_given_again_replaces_the_one_kept_from_the_parent(child) -> None:
    submit_child(child)
    attempts.recook(child, TASK, change="from 2", reason="fixture", remote_uses=(USE,))
    assert [use["from_attempt"] for use in remote_uses_of(child, 3)] == [2]


def test_an_empty_recook_keeps_no_remote_inputs(child) -> None:
    attempts.recook(child, TASK, change="fresh", reason="fixture", empty=True)
    assert remote_uses_of(child, 3) == []


def test_a_use_into_a_folder_the_inputs_lack_is_refused_at_the_recook(kitchen) -> None:  # noqa: F811
    root, _ = kitchen
    submit(kitchen)
    use = "vasp/bands/CHGCAR=vasp/CHGCAR"
    with pytest.raises(ValueError, match="vasp/bands"):
        attempts.recook(root, TASK, change="bands", reason="fixture", remote_uses=(use,))
    assert tasks.attempt_numbers(root, TASK) == [1]


def test_a_file_missing_from_the_parents_run_folder_stops_the_submit_first(child) -> None:
    cluster = MissingSourceCluster()
    with pytest.raises(ValueError, match="attempt 1's run folder has no vasp/CHGCAR"):
        submit_child(child, cluster)
    assert not any("mkdir" in line for line in cluster.remote_lines())
