"""Storage, provenance, probes and CLI regression contracts."""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import kitchen
import suppliers

ROOT = Path(__file__).resolve().parents[1]


class StorageTests(unittest.TestCase):
    def test_layout_and_retrieval_provenance_preserve_identical_samples(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = kitchen.storage(Path(temporary))
            self.assertTrue(all((root / name).is_dir() for name in kitchen.LAYOUT))
            bundles = [
                kitchen.save_sample(root, "fixture", "record", b"sample", "fixture.test")
                for _ in range(2)
            ]
            self.assertNotEqual(*bundles)
            for bundle in bundles:
                record = json.loads((bundle / "provenance.json").read_text())
                self.assertEqual((bundle / "artifact").read_bytes(), b"sample")
                self.assertEqual(record["bytes"], 6)
                self.assertEqual(record["sha256"], hashlib.sha256(b"sample").hexdigest())
                self.assertEqual(record["identifier"], "record")
                self.assertTrue(record["retrieved_at"].endswith("+00:00"))

    def test_task_validation_and_existing_task_protection(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = kitchen.storage(Path(temporary))
            for name in ("../escape", "", "a/b", "a b", "x" * 81):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    kitchen.init_task(root, name)
            task = kitchen.init_task(root, "fixture-task")
            record = json.loads((task / "task.json").read_text())
            self.assertEqual(record["jobs"], [])
            self.assertIsNone(record["budget"]["cpu_hours"])
            self.assertTrue(
                all(
                    (task / name).exists()
                    for name in (
                        "inputs",
                        "outputs",
                        "code",
                        "plan.md",
                        "decisions.md",
                        "report.md",
                    )
                )
            )
            (task / "plan.md").write_text("preserve")
            with self.assertRaises(FileExistsError):
                kitchen.init_task(root, "fixture-task")
            self.assertEqual((task / "plan.md").read_text(), "preserve")

    def test_stock_checks_hashes_reuses_cache_and_detects_corruption(self):
        payload = b"pinned fixture"
        digest = hashlib.sha256(payload).hexdigest()
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(os.environ, {"MATERIALS_STORAGE_ROOT": temporary}),
            patch.object(
                kitchen, "PUBLIC_SAMPLES", {"sample": ("nep", "repo/revision/sample", digest)}
            ),
            patch.object(
                suppliers,
                "remote",
                return_value=(payload, "text/plain", "raw.githubusercontent.com"),
            ) as remote,
        ):
            first = kitchen.stock()
            self.assertEqual(kitchen.stock(), first)
            remote.assert_called_once()
            Path(first["sample"]).write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "checksum"):
                kitchen.stock()
            self.assertEqual(Path(first["sample"]).read_bytes(), b"corrupt")

    def test_bad_download_is_not_stored_as_a_pinned_sample(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(os.environ, {"MATERIALS_STORAGE_ROOT": temporary}),
            patch.object(
                kitchen, "PUBLIC_SAMPLES", {"sample": ("nep", "repo/revision/sample", "0" * 64)}
            ),
            patch.object(suppliers, "remote", return_value=(b"bad", "text/plain", "fixture")),
        ):
            with self.assertRaises(ValueError):
                kitchen.stock()
            self.assertFalse(list((Path(temporary) / "raw").rglob("sample")))


class ProbeTests(unittest.TestCase):
    def test_pending_failed_and_successful_source_statuses(self):
        with patch.object(suppliers, "remote", side_effect=suppliers.Pending("configure fixture")):
            self.assertEqual(kitchen.probe("mp")["status"], "pending")
        with patch.object(suppliers, "remote", side_effect=ValueError("fixture failed")):
            self.assertEqual(kitchen.probe("mp")["status"], "failed")
        payload = b'{"data":[{"material_id":"fixture","formula_pretty":"Si"}]}'
        with patch.object(
            suppliers, "remote", return_value=(payload, "application/json", "fixture")
        ):
            self.assertEqual(kitchen.probe("mp")["status"], "verified sample")

    def test_cp2k_partial_status_when_second_library_is_unavailable(self):
        with patch.object(
            suppliers,
            "remote",
            side_effect=[(b"DZVP", "text/plain", "fixture"), ValueError("missing potential")],
        ):
            self.assertEqual(kitchen.probe("cp2k-data")["status"], "partial")

    def test_potcar_directory_presence_without_reading_licensed_contents(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(os.environ, {"VASP_PP_PATH": temporary}),
        ):
            self.assertEqual(kitchen.probe("vasp-potcar")["status"], "pending")
            (Path(temporary) / "POTCAR").write_text("fixture placeholder")
            with patch.object(
                Path, "read_bytes", side_effect=AssertionError("read licensed content")
            ):
                self.assertEqual(kitchen.probe("vasp-potcar")["status"], "verified directory")


class CliTests(unittest.TestCase):
    def invoke(self, *arguments):
        output = io.StringIO()
        with (
            patch.object(sys, "argv", ["kitchen.py", *arguments]),
            contextlib.redirect_stdout(output),
        ):
            code = kitchen.main()
        return code, json.loads(output.getvalue())

    def test_catalog_exposes_current_interfaces_without_live_calls(self):
        with (
            patch.object(suppliers, "remote", side_effect=AssertionError("network")),
            patch.object(kitchen.equipment, "read_command", side_effect=AssertionError("process")),
        ):
            code, result = self.invoke("catalog")
            self.assertEqual(code, 0)
            self.assertEqual(set(result["sources"]), set(suppliers.CATALOG))
            self.assertIn("vasp", result["backends"])
            self.assertIn("mace", result["model_repositories"])

    def test_source_save_keeps_query_tokens_out_of_provenance(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(os.environ, {"MATERIALS_STORAGE_ROOT": temporary}),
            patch.object(suppliers, "remote", return_value=(b"fixture", "text/plain", "fixture")),
        ):
            code, result = self.invoke(
                "source",
                "nep",
                "--url",
                "https://raw.githubusercontent.com/repo/file?token=secret-fixture",
                "--save",
            )
            self.assertEqual(code, 0)
            record = (Path(result["bundle"]) / "provenance.json").read_text()
            self.assertNotIn("secret-fixture", record)
            self.assertEqual(json.loads(record)["identifier"], "/repo/file")

    def test_invalid_source_modes_fail_before_retrieval(self):
        cases = [
            ("mp", "--file", "file"),
            ("uploads", "--url", "https://fixture.test"),
            ("vasp-potcar", "--file", "POTCAR"),
            ("uploads", "--save"),
        ]
        with (
            patch.object(suppliers, "remote") as remote,
            patch.object(suppliers, "local_file") as local,
        ):
            for arguments in cases:
                with (
                    self.subTest(arguments=arguments),
                    contextlib.redirect_stderr(io.StringIO()),
                    self.assertRaises(SystemExit) as stopped,
                ):
                    self.invoke("source", *arguments)
                self.assertEqual(stopped.exception.code, 2)
            remote.assert_not_called()
            local.assert_not_called()

    def test_pending_probe_has_nonzero_exit_and_structured_result(self):
        with patch.object(kitchen, "probe", return_value={"status": "pending"}):
            code, result = self.invoke("source", "mp")
            self.assertEqual(code, 1)
            self.assertEqual(result["status"], "pending")

    def test_real_cli_can_prepare_and_inspect_files_without_engines(self):
        with tempfile.TemporaryDirectory() as temporary:
            environment = os.environ.copy()
            environment["MATERIALS_STORAGE_ROOT"] = temporary
            commands = [
                ["init"],
                ["task", "cli-fixture"],
                ["models", "repos"],
                [
                    "prepare",
                    "vasp",
                    str(ROOT / "fixtures/structure.extxyz"),
                    str(Path(temporary) / "vasp"),
                ],
                ["inspect-output", "vasp", str(ROOT / "fixtures/vasp.out")],
                ["inspect-nep", str(ROOT / "fixtures/nep.header")],
            ]
            for arguments in commands:
                with self.subTest(arguments=arguments):
                    result = subprocess.run(
                        [sys.executable, "-B", str(ROOT / "kitchen.py"), *arguments],
                        cwd=temporary,
                        env=environment,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIsInstance(json.loads(result.stdout), dict)
            self.assertFalse((Path(temporary) / "vasp/POTCAR").exists())

    def test_full_local_infrastructure_check_uses_temporary_storage(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(
                os.environ,
                {
                    "MATERIALS_STORAGE_ROOT": temporary,
                    "MPLCONFIGDIR": str(Path(temporary) / "mpl"),
                    "XDG_CACHE_HOME": str(Path(temporary) / "cache"),
                },
            ),
            patch.object(suppliers, "remote", side_effect=AssertionError("unexpected network")),
        ):
            result = kitchen.local_checks()
            self.assertEqual(result["status"], "passed")
            self.assertEqual(len(result["versions"]), 9)


class CliDispatchTests(unittest.TestCase):
    invoke = CliTests.invoke

    # Keep these focused on user-visible status and option propagation.
    def test_check_keeps_pending_remote_separate_from_local_success(self):
        with (
            patch.object(kitchen, "local_checks", return_value={"status": "passed"}),
            patch.object(kitchen.equipment, "inventory", return_value={}),
            patch.object(kitchen.equipment, "scheduler_check", return_value={"status": "pending"}),
            patch.object(
                kitchen, "probe", side_effect=AssertionError("offline check probed sources")
            ),
        ):
            code, result = self.invoke("check")
            self.assertEqual(code, 0)
            self.assertEqual(result["local"]["status"], "passed")
            self.assertEqual(result["scheduler"]["status"], "pending")
            self.assertNotIn("sources", result)

    def test_online_check_retains_per_source_failure_statuses(self):
        with (
            patch.object(kitchen, "local_checks", return_value={"status": "passed"}),
            patch.object(kitchen.equipment, "inventory", return_value={}),
            patch.object(kitchen.equipment, "scheduler_check", return_value={"status": "pending"}),
            patch.object(
                kitchen,
                "probe",
                side_effect=lambda name: {"status": "failed" if name == "cod" else "pending"},
            ),
        ):
            _, result = self.invoke("check", "--online")
            self.assertEqual(set(result["sources"]), set(suppliers.CATALOG))
            self.assertEqual(result["sources"]["cod"]["status"], "failed")

    def test_model_selection_flags_reach_the_metadata_planner(self):
        import models

        with patch.object(
            models, "plan", return_value={"weights_downloaded": False, "inference_performed": False}
        ) as plan:
            code, result = self.invoke(
                "models", "plan", "mace", "--tag", "fixture", "--asset", "small.model", "--save"
            )
            self.assertEqual(code, 0)
            self.assertFalse(result["weights_downloaded"])
            self.assertEqual(plan.call_args.kwargs["tag"], "fixture")
            self.assertEqual(plan.call_args.kwargs["asset"], "small.model")
            self.assertTrue(plan.call_args.kwargs["save"])

    def test_bad_query_parameter_fails_without_a_request(self):
        with (
            patch.object(suppliers, "remote") as remote,
            contextlib.redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit) as stopped,
        ):
            self.invoke("source", "mp", "--param", "missing-equals")
        self.assertEqual(stopped.exception.code, 2)
        remote.assert_not_called()
