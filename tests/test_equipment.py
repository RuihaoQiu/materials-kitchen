"""File adapters and read-only compute contracts; no scientific execution."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from ase.io import read

import equipment

ROOT = Path(__file__).resolve().parents[1]


class PreparationTests(unittest.TestCase):
    def test_all_engine_files_round_trip_without_starting_a_process(self):
        atoms = read(ROOT / "fixtures/structure.extxyz")
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.object(
                equipment.subprocess,
                "run",
                side_effect=AssertionError("preparation launched a process"),
            ),
        ):
            for engine, (filename, format_name, template, _) in equipment.INPUTS.items():
                with self.subTest(engine=engine):
                    target = Path(temporary) / engine
                    source = {"sha256": "fixture", "record_id": "sample"}
                    equipment.prepare(engine, atoms, target, source=source)
                    restored = read(
                        target / filename,
                        format=format_name,
                        **({"Z_of_type": {1: 14}} if engine == "lammps" else {}),
                    )
                    self.assertEqual(restored.get_chemical_symbols(), atoms.get_chemical_symbols())
                    if engine != "cp2k":
                        np.testing.assert_allclose(restored.cell, atoms.cell, atol=1e-9)
                    np.testing.assert_allclose(restored.positions, atoms.positions, atol=1e-9)
                    record = json.loads((target / "provenance.json").read_text())
                    self.assertEqual(record["source"], source)
                    self.assertEqual(record["length_unit"], "angstrom")
                    self.assertEqual(record["periodicity"], [True] * 3)
                    np.testing.assert_allclose(record["cell"], atoms.cell)
                    for name, digest in record["files"].items():
                        self.assertEqual(
                            hashlib.sha256((target / name).read_bytes()).hexdigest(), digest
                        )
                    self.assertTrue((target / template).read_text())
                    self.assertFalse((target / "POTCAR").exists())
                    before = (target / filename).read_bytes()
                    with self.assertRaises(FileExistsError):
                        equipment.prepare(engine, atoms, target)
                    self.assertEqual((target / filename).read_bytes(), before)

    def test_fixture_markers_do_not_claim_convergence(self):
        for engine in equipment.INPUTS:
            with self.subTest(engine=engine):
                result = equipment.inspect_output(engine, ROOT / f"fixtures/{engine}.out")
                self.assertFalse(result["prefix_truncated"])
                self.assertNotIn("converged", result)
                if engine == "gpumd":
                    self.assertEqual(result["numeric_rows"], 2)
                    self.assertIn("do not establish", result["completion"])
                else:
                    self.assertTrue(result["completion_marker_seen"])

    def test_missing_marker_and_marker_beyond_prefix_are_not_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "output"
            path.write_text("unfinished\n")
            self.assertFalse(equipment.inspect_output("vasp", path)["completion_marker_seen"])
            path.write_text("x" * (2 * 1024 * 1024) + "General timing and accounting informations")
            result = equipment.inspect_output("vasp", path)
            self.assertTrue(result["prefix_truncated"])
            self.assertFalse(result["completion_marker_seen"])

    def test_nep_header_is_text_only_and_rejects_inconsistent_species(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "nep.txt"
            for text in ("nep4 2 Si O\n", "nep3_zbl 1 Si\n"):
                path.write_text(text)
                result = equipment.model_metadata(path)
                self.assertEqual(len(result["species"]), int(text.split()[1]))
            for text in ("pickle blob", "nep4 2 Si", "nep4 0", "nep9 1 Si", "nep4 -1 Si"):
                with self.subTest(text=text):
                    path.write_text(text)
                    with self.assertRaises(ValueError):
                        equipment.model_metadata(path)


class ComputeTests(unittest.TestCase):
    def test_inventory_checks_visibility_without_running_engines(self):
        with (
            patch.object(equipment.shutil, "which", return_value=None),
            patch.object(equipment.importlib.util, "find_spec", return_value=None),
            patch.object(equipment.subprocess, "run") as run,
        ):
            result = equipment.inventory()
            self.assertIn("awaiting", result["vasp"]["status"])
            self.assertIn("awaiting", result["pytorch"]["status"])
            self.assertEqual(result["nep"]["status"], "metadata adapter only")
            run.assert_not_called()

    def test_missing_ssh_and_scheduler_report_pending_without_processes(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(equipment.shutil, "which", return_value=None),
            patch.object(equipment.subprocess, "run") as run,
        ):
            self.assertEqual(equipment.compute_inventory()["status"], "pending")
            self.assertEqual(equipment.scheduler_check()["status"], "pending")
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
                equipment, "remote_read", return_value={"status": "verified read-only"}
            ) as remote,
        ):
            result = equipment.compute_inventory()
            self.assertEqual(set(result), set(equipment.INPUTS))
            remote.assert_any_call("fixture-host", ["command", "-v", "/opt/vasp/vasp_std"])
            self.assertTrue(
                all(call.args[1][:2] == ["command", "-v"] for call in remote.call_args_list)
            )

    def test_ssh_is_batch_only_and_preserves_host_verification(self):
        with patch.object(equipment, "read_command", return_value={}) as run:
            equipment.remote_read("user@fixture-host", ["squeue", "--jobs", "123"])
            command = run.call_args.args[0]
            self.assertIn("-oBatchMode=yes", command)
            self.assertIn("-oStrictHostKeyChecking=yes", command)
            self.assertEqual(command[-2], "user@fixture-host")
        for host in ("-oProxyCommand=bad", "host;bad", "user@host bad", "ssh://host"):
            with self.subTest(host=host), patch.object(equipment, "read_command") as run:
                with self.assertRaises(ValueError):
                    equipment.remote_read(host, ["sinfo"])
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
                patch.object(equipment, "remote_read") as remote,
            ):
                with self.assertRaises(ValueError):
                    equipment.compute_inventory()
                remote.assert_not_called()

    def test_scheduler_queries_partitions_or_existing_jobs_only(self):
        with (
            patch.dict(os.environ, {"MATERIALS_COMPUTE_SSH": "fixture"}, clear=True),
            patch.object(equipment, "remote_read", return_value={}) as remote,
        ):
            equipment.scheduler_check()
            self.assertEqual(remote.call_args.args[1][0], "sinfo")
            equipment.scheduler_check("123_4")
            self.assertEqual(
                remote.call_args.args[1][:4], ["squeue", "--noheader", "--jobs", "123_4"]
            )
            for value in ("-1", "123;bad", "all", "1 2"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    equipment.scheduler_check(value)

    def test_read_command_failures_and_output_are_bounded(self):
        with patch.object(
            equipment.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 15)
        ):
            self.assertEqual(equipment.read_command(["ssh"])["reason"], "TimeoutExpired")
        with patch.object(equipment.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(equipment.read_command(["ssh"])["reason"], "FileNotFoundError")
        completed = subprocess.CompletedProcess([], 1, "", "x" * 1000)
        with patch.object(equipment.subprocess, "run", return_value=completed):
            self.assertEqual(len(equipment.read_command(["ssh"])["reason"]), 500)
        completed = subprocess.CompletedProcess([], 0, "\n".join(str(i) for i in range(30)), "")
        with patch.object(equipment.subprocess, "run", return_value=completed) as run:
            self.assertEqual(len(equipment.read_command(["ssh"])["rows"]), 20)
            self.assertEqual(run.call_args.kwargs["timeout"], 15)


class MockBudgetTests(unittest.TestCase):
    def test_reservations_rejection_and_single_refund(self):
        jobs = equipment.MockJobs(2, 1)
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
