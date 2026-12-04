"""Setup success and failure contracts with installers and subprocesses mocked."""

import contextlib
import io
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import setup_environment as setup

ROOT = Path(__file__).resolve().parents[1]


class SharedSetupTests(unittest.TestCase):
    def execute(self, root, *, checked=True, failed_checks=False, failed_import=False):
        for name in ("pyproject.toml", "uv.lock", "requirements-tools.lock"):
            (root / name).write_text("fixture lock\n")
        tools_python = setup.python_in(root / ".kitchen/tools-env")
        tools_python.parent.mkdir(parents=True)
        tools_python.touch()
        calls = []

        def output(command, **options):
            calls.append(command)
            if "--version" in command:
                return "uv fixture\n"
            if "-c" in command:
                if failed_import:
                    raise subprocess.CalledProcessError(1, command)
                return json.dumps({"python_version": "fixture", "versions": {"ase": "fixture"}})
            if "freeze" in command:
                return "ase==fixture\n"
            if command[-1] == "check":
                return json.dumps(
                    {
                        "local": {"status": "failed" if failed_checks else "passed"},
                        "scheduler": {"status": "pending"},
                    }
                )
            raise AssertionError("unexpected subprocess " + repr(command))

        arguments = ["setup_environment.py"] + (["--check"] if checked else [])
        with (
            patch.object(setup, "ROOT", root),
            patch.object(setup.platform, "platform", return_value="fixture-platform"),
            patch.object(sys, "argv", arguments),
            patch.object(
                setup.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)
            ) as run,
            patch.object(setup.subprocess, "check_output", side_effect=output),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code = setup.main()
        report = json.loads((root / ".kitchen/provenance/python-environment.json").read_text())
        self.assertTrue(
            all("--locked" in call.args[0] for call in run.call_args_list if "sync" in call.args[0])
        )
        self.assertFalse(any("--online" in call for call in calls))
        return code, report

    def test_success_records_locks_versions_and_pending_remote_separately(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            code, report = self.execute(root)
            self.assertEqual(code, 0)
            self.assertEqual(report["status"], "ready")
            self.assertEqual(len(report["locks"]), 3)
            self.assertIn("fixtures only", report["infrastructure_checks"])
            self.assertTrue((root / ".kitchen/provenance/python-installed.txt").is_file())
            self.assertNotIn("stage", report)

    def test_failed_import_cannot_report_ready(self):
        with tempfile.TemporaryDirectory() as temporary:
            code, report = self.execute(Path(temporary), failed_import=True)
            self.assertEqual(code, 1)
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["stage"], "imports and dependency record")

    def test_failed_fixture_check_cannot_report_ready(self):
        with tempfile.TemporaryDirectory() as temporary:
            code, report = self.execute(Path(temporary), failed_checks=True)
            self.assertEqual(code, 1)
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["stage"], "fixture infrastructure checks")

    def test_optional_check_is_not_claimed_when_skipped(self):
        with tempfile.TemporaryDirectory() as temporary:
            code, report = self.execute(Path(temporary), checked=False)
            self.assertEqual(code, 0)
            self.assertNotIn("infrastructure_checks", report)


class ApiSetupTests(unittest.TestCase):
    def test_api_subset_is_hash_locked_and_excludes_scientific_packages(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "setup_api.py", root / "setup_api.py")
            shutil.copyfile(ROOT / "uv.lock", root / "uv.lock")

            def create(builder, directory):
                Path(directory).mkdir(parents=True)

            with (
                patch("venv.EnvBuilder.create", create),
                patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)) as run,
                patch("subprocess.check_output", return_value="requests==fixture\n"),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                runpy.run_path(str(root / "setup_api.py"), run_name="__main__")
            lock = (root / ".kitchen/api-env/requirements.lock").read_text()
            names = {
                line.split("==")[0]
                for line in lock.splitlines()
                if line and not line.startswith("#")
            }
            self.assertEqual(
                names, {"requests", "certifi", "charset-normalizer", "idna", "urllib3"}
            )
            self.assertTrue(
                all(
                    "--hash=sha256:" in line
                    for line in lock.splitlines()
                    if line and not line.startswith("#")
                )
            )
            self.assertIn("--require-hashes", run.call_args.args[0])

    def test_unapproved_package_source_is_rejected_before_installation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copyfile(ROOT / "setup_api.py", root / "setup_api.py")
            (root / "uv.lock").write_text(
                '[[package]]\nname="requests"\nversion="fixture"\n[package.source]\nregistry="https://unapproved.test"\n'
            )
            with (
                patch("venv.EnvBuilder.create") as create,
                patch("subprocess.run") as run,
                self.assertRaises(RuntimeError),
            ):
                runpy.run_path(str(root / "setup_api.py"), run_name="__main__")
            create.assert_not_called()
            run.assert_not_called()
