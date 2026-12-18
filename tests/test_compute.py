"""Read-only compute access over SSH/Slurm, and the mock job budget."""

import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import compute, engines

READ_TIMEOUT_SECONDS = 15
REASON_LIMIT_CHARS = 500
ROW_LIMIT = 20


def test_missing_ssh_and_scheduler_are_pending_without_processes(isolated_settings: Path) -> None:
    with (
        patch.object(compute.shutil, "which", return_value=None),
        patch.object(compute.subprocess, "run") as run,
    ):
        assert compute.compute_inventory()["status"] == "pending"
        assert compute.scheduler_check()["status"] == "pending"
    run.assert_not_called()


def test_remote_inventory_only_resolves_configured_commands(isolated_settings: Path) -> None:
    os.environ.update(
        {"MATERIALS_COMPUTE_SSH": "fixture-host", "REMOTE_VASP_EXECUTABLE": "/opt/vasp/vasp_std"}
    )
    verified = {"status": "verified read-only"}
    with patch.object(compute, "remote_read", return_value=verified) as remote:
        result = compute.compute_inventory()
    assert set(result) == set(engines.INPUTS)
    remote.assert_any_call("fixture-host", ["command", "-v", "/opt/vasp/vasp_std"])
    assert all(call.args[1][:2] == ["command", "-v"] for call in remote.call_args_list)


def test_ssh_is_batch_only_and_keeps_host_key_checking() -> None:
    with patch.object(compute, "read_command", return_value={}) as run:
        compute.remote_read("user@fixture-host", ["squeue", "--jobs", "123"])
    command = run.call_args.args[0]
    assert {"-oBatchMode=yes", "-oStrictHostKeyChecking=yes"} <= set(command)
    assert command[-2] == "user@fixture-host"


@pytest.mark.parametrize("host", ["-oProxyCommand=bad", "host;bad", "user@host bad", "ssh://host"])
def test_unsafe_ssh_host_is_rejected_before_running(host: str) -> None:
    with patch.object(compute, "read_command") as run:
        with pytest.raises(ValueError):
            compute.remote_read(host, ["sinfo"])
    run.assert_not_called()


@pytest.mark.parametrize("binary", ["vasp; bad", "-bad", "$(bad)", "path with space"])
def test_remote_executable_rejects_shell_syntax(isolated_settings: Path, binary: str) -> None:
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "REMOTE_VASP_EXECUTABLE": binary})
    with patch.object(compute, "remote_read") as remote:
        with pytest.raises(ValueError):
            compute.compute_inventory()
    remote.assert_not_called()


def test_scheduler_queries_partitions_or_one_existing_job(isolated_settings: Path) -> None:
    os.environ["MATERIALS_COMPUTE_SSH"] = "fixture"
    with patch.object(compute, "remote_read", return_value={}) as remote:
        compute.scheduler_check()
        assert remote.call_args.args[1][0] == "sinfo"
        compute.scheduler_check("123_4")
        command = remote.call_args.args[1]
        assert (command[0], command[-2:]) == ("sacct", ["--jobs", "123_4"])


@pytest.mark.parametrize("job_id", ["-1", "123;bad", "all", "1 2"])
def test_invalid_job_id_is_rejected(isolated_settings: Path, job_id: str) -> None:
    with pytest.raises(ValueError):
        compute.scheduler_check(job_id)


def test_lsf_scheduler_lists_queues(isolated_settings: Path) -> None:
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "MATERIALS_SCHEDULER": "lsf"})
    with patch.object(compute, "remote_read", return_value={}) as remote:
        compute.scheduler_check()
    assert remote.call_args.args[1][0] == "bqueues"


@pytest.mark.parametrize("job_id", ["123", "123[4]"])
def test_lsf_scheduler_queries_one_job(isolated_settings: Path, job_id: str) -> None:
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "MATERIALS_SCHEDULER": "lsf"})
    with patch.object(compute, "remote_read", return_value={}) as remote:
        compute.scheduler_check(job_id)
    command = remote.call_args.args[1]
    assert (command[0], command[-1]) == ("bjobs", job_id)


def test_unknown_job_is_not_reported_as_verified(isolated_settings: Path) -> None:
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "MATERIALS_SCHEDULER": "lsf"})
    empty = {"status": "verified read-only", "rows": []}
    with patch.object(compute, "remote_read", return_value=empty):
        assert compute.scheduler_check("123")["status"] == "not found"


@pytest.mark.parametrize("job_id", ["123_4", "123[a]", "123;bad"])
def test_lsf_rejects_job_ids_in_other_formats(isolated_settings: Path, job_id: str) -> None:
    os.environ["MATERIALS_SCHEDULER"] = "lsf"
    with pytest.raises(ValueError):
        compute.scheduler_check(job_id)


def test_unknown_scheduler_is_rejected(isolated_settings: Path) -> None:
    os.environ["MATERIALS_SCHEDULER"] = "pbs"
    with pytest.raises(ValueError):
        compute.scheduler_check()


def test_remote_inventory_loads_the_configured_module(isolated_settings: Path) -> None:
    os.environ.update(
        {"MATERIALS_COMPUTE_SSH": "fixture-host", "REMOTE_VASP_MODULE": "vasp/6.3.0_amd"}
    )
    with patch.object(compute, "remote_read", return_value={}) as remote:
        compute.compute_inventory()
    remote.assert_any_call(
        "fixture-host", ["bash", "-lc", "module load vasp/6.3.0_amd && command -v vasp_std"]
    )


@pytest.mark.parametrize("module", ["vasp; bad", "-bad", "$(bad)", "two modules"])
def test_remote_module_rejects_shell_syntax(isolated_settings: Path, module: str) -> None:
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "REMOTE_VASP_MODULE": module})
    with patch.object(compute, "remote_read") as remote:
        with pytest.raises(ValueError):
            compute.compute_inventory()
    remote.assert_not_called()


def test_engine_missing_on_remote_says_so(isolated_settings: Path) -> None:
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "REMOTE_VASP_MODULE": "vasp/6.3.0"})
    silent_failure = {"status": "failed", "reason": "", "exit": 1}
    with patch.object(compute, "remote_read", return_value=silent_failure):
        reason = compute.compute_inventory()["vasp"]["reason"]
    assert reason == "vasp_std not found on the remote PATH after module load vasp/6.3.0"


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (subprocess.TimeoutExpired("ssh", 15), "TimeoutExpired"),
        (FileNotFoundError, "FileNotFoundError"),
    ],
)
def test_command_failures_report_only_their_type(failure: Exception, reason: str) -> None:
    with patch.object(compute.subprocess, "run", side_effect=failure):
        assert compute.read_command(["ssh"])["reason"] == reason


def test_command_error_output_is_truncated() -> None:
    completed = subprocess.CompletedProcess([], 1, "", "x" * 1000)
    with patch.object(compute.subprocess, "run", return_value=completed):
        assert len(compute.read_command(["ssh"])["reason"]) == REASON_LIMIT_CHARS


def test_command_output_rows_and_runtime_are_bounded() -> None:
    completed = subprocess.CompletedProcess([], 0, "\n".join(map(str, range(30))), "")
    with patch.object(compute.subprocess, "run", return_value=completed) as run:
        assert len(compute.read_command(["ssh"])["rows"]) == ROW_LIMIT
    assert run.call_args.kwargs["timeout"] == READ_TIMEOUT_SECONDS


@pytest.fixture
def exhausted_budget() -> tuple[compute.MockJobs, str]:
    jobs = compute.MockJobs(2, 1)
    first = jobs.submit(1, 1)
    assert jobs.submit(1, 0) != first
    return jobs, first


@pytest.mark.parametrize(("cpu", "gpu"), [(1, 0), (-1, 0), (0, -1)])
def test_over_budget_or_negative_reservation_is_rejected(exhausted_budget, cpu: int, gpu: int):
    jobs, _ = exhausted_budget
    with pytest.raises(ValueError):
        jobs.submit(cpu, gpu)
    assert jobs.remaining == [0, 0]


def test_cancel_refunds_a_reservation_exactly_once(exhausted_budget) -> None:
    jobs, first = exhausted_budget
    jobs.cancel(first)
    with pytest.raises(ValueError):
        jobs.cancel(first)
    assert jobs.remaining == [1, 1]


# What ssh prints when the shared master connection has as many sessions open as the server allows.
REFUSED = subprocess.CompletedProcess(
    [],
    255,
    "",
    "mux_client_request_session: session request failed: Session open refused by "
    "peer\nuser@cluster: Permission denied (publickey,gssapi-with-mic,password).\n",
)


def answers(*results: subprocess.CompletedProcess):
    return patch.object(compute.subprocess, "run", side_effect=list(results))


def test_a_refused_session_is_tried_again_after_a_pause() -> None:
    done = subprocess.CompletedProcess([], 0, "ok\n", "")
    with answers(REFUSED, done), patch.object(compute.time, "sleep") as pause:
        output = compute.remote_run("fixture", "true")
    assert (output, pause.call_count) == ("ok\n", 1)


def test_a_scheduler_read_is_tried_again_when_its_session_is_refused() -> None:
    done = subprocess.CompletedProcess([], 0, "4242|RUN|60\n", "")
    with answers(REFUSED, done), patch.object(compute.time, "sleep"):
        assert compute.read_command(["ssh"])["rows"] == ["4242|RUN|60"]


def test_sessions_refused_every_time_are_not_reported_as_a_failed_login() -> None:
    refusals = [REFUSED] * (compute.SESSION_RETRIES + 1)
    with answers(*refusals), patch.object(compute.time, "sleep"):
        with pytest.raises(ValueError, match="not a failed login"):
            compute.remote_run("fixture", "true")


def test_a_real_login_failure_is_not_tried_again() -> None:
    denied = subprocess.CompletedProcess([], 255, "", "user@cluster: Permission denied.\n")
    with answers(denied), patch.object(compute.time, "sleep") as pause:
        with pytest.raises(ValueError, match="Permission denied"):
            compute.remote_run("fixture", "true")
    assert pause.call_count == 0
