"""Provisioning failures must never leave a ready report or change the lock."""

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import setup_environment as setup


class SetupFailureTests(unittest.TestCase):
    def test_wrong_python_exits_before_creating_an_environment(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with (
                patch.object(setup, "ROOT", root),
                patch.object(setup.sys, "argv", ["setup_environment.py"]),
                patch.object(setup.sys, "version_info", (3, 11)),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as stopped:
                    setup.main()
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(list(root.iterdir()), [])

    def test_failed_locked_sync_is_incomplete_and_preserves_locks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in ("pyproject.toml", "uv.lock", "requirements-tools.lock"):
                (root / name).write_text("fixture lock\n", encoding="utf-8")
            tools_python = setup.python_in(root / ".kitchen/tools-env")
            tools_python.parent.mkdir(parents=True)
            tools_python.touch()
            synced = []

            def run(command, **kwargs):
                if "sync" in command:
                    synced.append((command, kwargs))
                    raise subprocess.CalledProcessError(2, command)
                return subprocess.CompletedProcess(command, 0)

            with (
                patch.object(setup, "ROOT", root),
                patch.object(setup.platform, "platform", return_value="fixture-platform"),
                patch.object(setup.sys, "argv", ["setup_environment.py"]),
                patch.object(setup.subprocess, "run", side_effect=run),
                patch.object(setup.subprocess, "check_output", return_value="uv fixture\n"),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(setup.main(), 1)
            report = json.loads((root / ".kitchen/provenance/python-environment.json").read_text())
            self.assertEqual(report["status"], "incomplete")
            self.assertEqual(report["stage"], "locked project sync")
            self.assertNotIn("versions", report)
            self.assertIn("--locked", synced[0][0])
            self.assertEqual(synced[0][1]["env"]["UV_PROJECT_ENVIRONMENT"], str(root / ".venv"))
            for name in ("pyproject.toml", "uv.lock", "requirements-tools.lock"):
                self.assertEqual((root / name).read_text(), "fixture lock\n")


if __name__ == "__main__":
    unittest.main()
