"""Exercise the whole source-report workflow using tiny synthetic responses."""

import contextlib
import hashlib
import importlib.util
import io
import json
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_sources
import kitchen
import suppliers

ROOT = Path(__file__).resolve().parents[1]
CIF = b"data_fixture\n_cell_length_a 5\n_cell_length_b 5\n_cell_length_c 5\n_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\n_space_group_name_H-M_alt 'P 1'\nloop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\nSi1 Si 0 0 0\n"


class SourceReportTests(unittest.TestCase):
    def test_import_does_not_start_checks_or_write_reports(self):
        with (
            patch.object(suppliers, "remote", side_effect=AssertionError("import made a request")),
            patch.object(kitchen, "probe", side_effect=AssertionError("import checked access")),
            patch.object(Path, "write_text", side_effect=AssertionError("import wrote a report")),
        ):
            namespace = runpy.run_path(str(ROOT / "check_sources.py"), run_name="fixture_import")
            self.assertTrue(callable(namespace["main"]))

    def run_report(
        self, *, fail_source=None, parser_available=True, previous=False, malformed_previous=False
    ):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            storage = kitchen.storage(root / "data")
            samples = {
                "NEP-README.md": b"NEP fixture",
                "BASIS_MOLOPT": b"DZVP fixture",
                "GTH_POTENTIALS": b"GTH-PBE fixture",
            }
            pins = {
                name: (
                    "nep" if name == "NEP-README.md" else "cp2k-data",
                    "repo/revision/" + name,
                    hashlib.sha256(payload).hexdigest(),
                )
                for name, payload in samples.items()
            }
            seen = []

            def remote(source, *, url=None):
                seen.append(source)
                if source == fail_source:
                    raise ValueError("fixture source unavailable")
                payload = {
                    "cod": CIF,
                    "materials-cloud": b'{"hits":{"hits":[{"id":"fixture"}]}}',
                    "mptrj": b'{"id":23713842,"files":[{"name":"dataset","size":123}]}',
                    "published": b'{"data":{"id":"fixture"}}',
                    "kim": b'[{"kimcode":"fixture"}]',
                    "nist": b"interatomic potential",
                    "aflow": b"prototype encyclopedia",
                }.get(source)
                if source in ("nep", "cp2k-data"):
                    name = url.rsplit("/", 1)[-1]
                    payload = samples[name]
                return payload, "text/plain", "fixture.test"

            if previous:
                path = root / ".kitchen/provenance/mp-access-check.json"
                path.parent.mkdir(parents=True)
                path.write_text(
                    "not JSON"
                    if malformed_previous
                    else json.dumps(
                        {"checked_at": "fixture-time", "scope_limits": ["metadata only"]}
                    )
                )
            find_spec = importlib.util.find_spec
            with (
                patch.object(check_sources, "ROOT", root),
                patch.object(kitchen, "storage", return_value=storage),
                patch.object(kitchen, "PUBLIC_SAMPLES", pins),
                patch.object(suppliers, "remote", side_effect=remote),
                patch.object(
                    kitchen,
                    "probe",
                    return_value={"status": "pending", "evidence": "fixture access missing"},
                ),
                patch.object(
                    importlib.util,
                    "find_spec",
                    side_effect=lambda name: (
                        None if name == "ase" and not parser_available else find_spec(name)
                    ),
                ),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(check_sources.main(), 0)
            report = json.loads((root / ".kitchen/provenance/source-connections.json").read_text())
            self.assertNotIn("mp", seen)
            self.assertNotIn("nomad", seen)
            self.assertNotIn("aflow", seen[:-1])
            for result in report["sources"].values():
                if "bundle" in result:
                    bundle = Path(result["bundle"])
                    self.assertEqual(
                        hashlib.sha256((bundle / "artifact").read_bytes()).hexdigest(),
                        result["sha256"],
                    )
            return report

    def test_fresh_clone_reports_every_source_without_claiming_missing_checks(self):
        report = self.run_report()
        self.assertTrue(set(suppliers.CATALOG).issubset(report["sources"]))
        for name in ("mp", "nomad", "aflow"):
            self.assertEqual(report["sources"][name]["status"], "not checked")
        self.assertTrue(report["sources"]["cp2k-data"]["pinned_checksum_verified"])
        self.assertEqual(report["sources"]["cp2k-data"]["pseudopotentials"]["status"], "verified")
        self.assertEqual(report["sources"]["mptrj"]["status"], "metadata verified")
        self.assertEqual(report["sources"]["cp2k-compute-library"]["status"], "pending")

    def test_one_source_failure_does_not_stop_other_checks(self):
        report = self.run_report(fail_source="cod")
        self.assertEqual(report["sources"]["cod"]["status"], "incomplete")
        self.assertEqual(report["sources"]["nist"]["status"], "verified")
        self.assertEqual(report["sources"]["icsd"]["status"], "pending")

    def test_previous_evidence_and_missing_parser_remain_explicit(self):
        report = self.run_report(previous=True, parser_available=False)
        self.assertEqual(report["sources"]["mp"]["status"], "previously verified; not retested")
        self.assertEqual(report["sources"]["mp"]["checked_at"], "fixture-time")
        self.assertEqual(report["sources"]["cod"]["status"], "retrieval verified; parser pending")

    def test_unreadable_previous_report_does_not_abort_independent_checks(self):
        report = self.run_report(previous=True, malformed_previous=True)
        self.assertEqual(report["sources"]["mp"]["status"], "incomplete")
        self.assertEqual(report["sources"]["nist"]["status"], "verified")
