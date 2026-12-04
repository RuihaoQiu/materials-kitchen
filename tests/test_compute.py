"""Read-only compute contracts and the mock job budget; no scientific execution."""

import os
import subprocess
import unittest
from unittest.mock import patch

from materials_kitchen import compute, engines


class ComputeTests(unittest.TestCase):
    def test_missing_ssh_and_scheduler_report_pending_without_processes(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(compute.shutil, "which", return_value=None),
            patch.object(compute.subprocess, "run") as run,
        ):
            self.assertEqual(compute.compute_inventory()["status"], "pending")
            self.assertEqual(compute.scheduler_check()["status"], "pending")
            run.assert_not_called()

    def test_remote_inventory_only_resolves_configured_commands(self):
        with (
            patch.dict(
                os.environ,
                {
                    "MATERIALS_COMPUTE_SSH": "fixture-host",
                    "REMOTE_VASP_EXECUTABLE": "/opt/vasp/vasp_std",
                },
                clear=True,
            ),
            patch.object(
                compute, "remote_read", return_value={"status": "verified read-only"}
            ) as remote,
        ):
            result = compute.compute_inventory()
            self.assertEqual(set(result), set(engines.INPUTS))
            remote.assert_any_call("fixture-host", ["command", "-v", "/opt/vasp/vasp_std"])
            self.assertTrue(
                all(call.args[1][:2] == ["command", "-v"] for call in remote.call_args_list)
            )

    def test_ssh_is_batch_only_and_preserves_host_verification(self):
        with patch.object(compute, "read_command", return_value={}) as run:
            compute.remote_read("user@fixture-host", ["squeue", "--jobs", "123"])
            command = run.call_args.args[0]
            self.assertIn("-oBatchMode=yes", command)
            self.assertIn("-oStrictHostKeyChecking=yes", command)
            self.assertEqual(command[-2], "user@fixture-host")
        for host in ("-oProxyCommand=bad", "host;bad", "user@host bad", "ssh://host"):
            with self.subTest(host=host), patch.object(compute, "read_command") as run:
                with self.assertRaises(ValueError):
                    compute.remote_read(host, ["sinfo"])
                run.assert_not_called()

    def test_remote_executable_rejects_shell_syntax(self):
        for binary in ("vasp; bad", "-bad", "$(bad)", "path with space"):
            with (
                self.subTest(binary=binary),
                patch.dict(
                    os.environ,
                    {"MATERIALS_COMPUTE_SSH": "fixture", "REMOTE_VASP_EXECUTABLE": binary},
                    clear=True,
                ),
                patch.object(compute, "remote_read") as remote,
            ):
                with self.assertRaises(ValueError):
                    compute.compute_inventory()
                remote.assert_not_called()

    def test_scheduler_queries_partitions_or_existing_jobs_only(self):
        with (
            patch.dict(os.environ, {"MATERIALS_COMPUTE_SSH": "fixture"}, clear=True),
            patch.object(compute, "remote_read", return_value={}) as remote,
        ):
            compute.scheduler_check()
            self.assertEqual(remote.call_args.args[1][0], "sinfo")
            compute.scheduler_check("123_4")
            self.assertEqual(
                remote.call_args.args[1][:4], ["squeue", "--noheader", "--jobs", "123_4"]
            )
            for value in ("-1", "123;bad", "all", "1 2"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    compute.scheduler_check(value)

    def test_read_command_failures_and_output_are_bounded(self):
        with patch.object(
            compute.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 15)
        ):
            self.assertEqual(compute.read_command(["ssh"])["reason"], "TimeoutExpired")
        with patch.object(compute.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(compute.read_command(["ssh"])["reason"], "FileNotFoundError")
        completed = subprocess.CompletedProcess([], 1, "", "x" * 1000)
        with patch.object(compute.subprocess, "run", return_value=completed):
            self.assertEqual(len(compute.read_command(["ssh"])["reason"]), 500)
        completed = subprocess.CompletedProcess([], 0, "\n".join(str(i) for i in range(30)), "")
        with patch.object(compute.subprocess, "run", return_value=completed) as run:
            self.assertEqual(len(compute.read_command(["ssh"])["rows"]), 20)
            self.assertEqual(run.call_args.kwargs["timeout"], 15)


class MockBudgetTests(unittest.TestCase):
    def test_reservations_rejection_and_single_refund(self):
        jobs = compute.MockJobs(2, 1)
        first = jobs.submit(1, 1)
        second = jobs.submit(1, 0)
        self.assertNotEqual(first, second)
        self.assertEqual(jobs.remaining, [0, 0])
        for cpu, gpu in ((1, 0), (-1, 0), (0, -1)):
            with self.subTest(cpu=cpu, gpu=gpu), self.assertRaises(ValueError):
                jobs.submit(cpu, gpu)
        self.assertEqual(jobs.remaining, [0, 0])
        jobs.cancel(first)
        self.assertEqual(jobs.remaining, [1, 1])
        with self.assertRaises(ValueError):
            jobs.cancel(first)
        self.assertEqual(jobs.remaining, [1, 1])
