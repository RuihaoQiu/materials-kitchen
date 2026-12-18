"""Cooking on a Slurm cluster: the job request, submit, state, use, cancel and partitions."""

import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import TASK, FakeCluster, kitchen  # noqa: F401 (kitchen is a fixture)

from materials_kitchen import compute, cooking, slurm, task_view, tasks

SLURM_JOB = "77"
RUN_DIR = f"/work/fixture/mk/runs/{TASK}/attempt-1"
# sinfo groups a partition's nodes by state: cpu has 4 nodes, 2 of them idle; debug is down.
SINFO = """cpu*|up|2-00:00:00|64|2|0/128/0/128
cpu*|up|2-00:00:00|64|2|100/28/0/128
gpu|up|12:00:00|32|1|32/0/0/32
debug|down|30:00|8|1|0/8/0/8
MK-IDLE
cpu*|2
MK-PENDING
cpu
cpu,gpu
"""


class SlurmCluster(FakeCluster):
    """Answers like Slurm: sbatch, sacct with the job in `state`, sinfo and scancel."""

    def __init__(self, state: str = "RUNNING", elapsed: str = "60") -> None:
        super().__init__()
        self.state, self.elapsed = state, elapsed

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        line = argv[-1]
        if argv[0] != "ssh" or not any(word in line for word in ("sbatch", "sacct", "sinfo")):
            return super().__call__(argv, **kwargs)
        self.commands.append(argv)
        output = SINFO
        if "sbatch" in line:
            output = f"Submitted batch job {SLURM_JOB}\n"
        elif "sacct" in line and "JobID" in line:
            output = f"{SLURM_JOB}|{self.state}|{self.elapsed}\n"
        elif "sacct" in line:
            output = f"{self.state}|{self.elapsed}\n"
        return subprocess.CompletedProcess(argv, 0, output, "")


def slurm_script(folder: Path, directives: str, commands: str = "srun vasp_std\n") -> Path:
    script = folder / "job.slurm"
    script.write_text(f"#!/bin/bash\n{directives}{commands}")
    return script


STANDARD = "#SBATCH --partition=cpu\n#SBATCH -n 8\n#SBATCH --time=1:00:00\n"


@pytest.fixture
def on_slurm(kitchen):  # noqa: F811
    os.environ["MATERIALS_SCHEDULER"] = "slurm"
    return kitchen


def run(cluster: SlurmCluster, action, *args):
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        return action(*args)


def submit(on_slurm, cluster: SlurmCluster | None = None) -> SlurmCluster:
    root, inputs = on_slurm
    cluster = cluster or SlurmCluster()
    script = slurm_script(inputs, STANDARD)
    run(cluster, cooking.submit, root, TASK, 1, script, "potpaw_PBE")
    return cluster


def test_the_request_counts_tasks_times_cpus_per_task(tmp_path: Path) -> None:
    directives = "#SBATCH -p cpu\n#SBATCH --ntasks 8\n#SBATCH -c 2\n#SBATCH -t 1-2:30\n"
    request = slurm.job_request(slurm_script(tmp_path, directives))
    assert request == {"queue": "cpu", "cores": 16, "wall_minutes": 1590, "core_hours": 424.0}


@pytest.mark.parametrize(
    ("text", "minutes"),
    [("30", 30), ("30:30", 31), ("2:00:00", 120), ("1-0", 1440), ("1-2:30", 1590)],
)
def test_wall_time_is_read_in_every_slurm_form(text: str, minutes: int) -> None:
    assert slurm.wall_minutes(text) == minutes


@pytest.mark.parametrize(
    ("directives", "commands"),
    [
        ("#SBATCH -p cpu\n#SBATCH --time=60\n", "srun x\n#SBATCH -n 8\n"),
        ("#SBATCH -p cpu\n#SBATCH --time=60\n#SBATCH --nodes=2\n", ""),
        (STANDARD + "#SBATCH --ntasks=4\n", ""),
        ("#SBATCH -p cpu\n#SBATCH -n 8\n#SBATCH --time=soon\n", ""),
    ],
    ids=["after-first-command", "nodes-without-ntasks", "given-twice", "unreadable-time"],
)
def test_a_request_slurm_would_read_differently_is_refused(
    tmp_path: Path, directives: str, commands: str
) -> None:
    with pytest.raises(ValueError):
        slurm.job_request(slurm_script(tmp_path, directives, commands))


def test_submit_runs_sbatch_in_the_run_folder_and_keeps_the_job_id(on_slurm) -> None:
    cluster = submit(on_slurm)
    entry = tasks.ledger_entries(on_slurm[0], TASK)[-1]
    sent = (cluster.remote_lines()[-1], entry["result"]["job_id"], entry["arguments"]["cores"])
    assert sent == (f"cd {RUN_DIR}/vasp && sbatch job.slurm", SLURM_JOB, 8)


def test_status_reads_the_state_and_run_time_from_sacct(on_slurm) -> None:
    submit(on_slurm)
    cluster = SlurmCluster(state="CANCELLED by 1000", elapsed="345")
    checked = run(cluster, cooking.status, on_slurm[0], TASK, 1)
    assert (checked["state"], checked["run_seconds"]) == ("CANCELLED", 345)


def test_cancel_runs_scancel_on_the_recorded_job(on_slurm) -> None:
    submit(on_slurm)
    cluster = SlurmCluster()
    run(cluster, cooking.cancel, on_slurm[0], TASK, 1)
    assert cluster.remote_lines() == [f"scancel {SLURM_JOB}"]


def test_collect_records_what_an_ended_job_used(on_slurm) -> None:
    submit(on_slurm)
    result = run(SlurmCluster("COMPLETED", "1800"), cooking.collect, on_slurm[0], TASK, 1, ["x"])
    used = result["usage"]
    assert (used["run_seconds"], used["core_hours_used"]) == (1800.0, 4.0)


def test_collect_records_no_use_while_the_job_runs(on_slurm) -> None:
    submit(on_slurm)
    result = run(SlurmCluster("RUNNING"), cooking.collect, on_slurm[0], TASK, 1, ["x"])
    assert ("usage" not in result, len(result["warnings"])) == (True, 1)


def test_partitions_add_up_their_node_groups(on_slurm) -> None:
    rows = {row["queue"]: row for row in run(SlurmCluster(), cooking.queues)}
    cpu = rows["cpu"]
    shown = (cpu["nodes"], cpu["free_cores"], cpu["idle_nodes"], cpu["pending_jobs"])
    assert (sorted(rows), shown, cpu["run_limit_hours"]) == (["cpu", "gpu"], (4, 156, 2, 2), 48.0)


def test_preview_reads_a_slurm_script_next_to_its_partition(on_slurm) -> None:
    root, inputs = on_slurm
    script = slurm_script(inputs, STANDARD)
    preview = run(SlurmCluster(), cooking.preview, root, TASK, 1, script)
    assert (preview["cores"], preview["queue_now"]["free_cores"]) == (8, 156)


def test_a_slurm_job_that_failed_is_listed_as_a_problem(on_slurm) -> None:
    submit(on_slurm)
    run(SlurmCluster("FAILED"), cooking.status, on_slurm[0], TASK, 1)
    problems = task_view.view(on_slurm[0], TASK)["problems"]
    assert [problem["text"] for problem in problems] == [
        f"Job {SLURM_JOB} ended with FAILED: it failed, was killed or ran out of time."
    ]
