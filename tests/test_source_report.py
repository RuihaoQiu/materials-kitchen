"""Exercise the whole source-report workflow using tiny synthetic responses."""

import contextlib
import hashlib
import importlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from materials_kitchen import cli, config, source_report, sources

CIF = b"data_fixture\n_cell_length_a 5\n_cell_length_b 5\n_cell_length_c 5\n_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\n_space_group_name_H-M_alt 'P 1'\nloop_\n_atom_site_label\n_atom_site_type_symbol\n_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\nSi1 Si 0 0 0\n"


class SourceReportTests(unittest.TestCase):
    def test_import_does_not_start_checks_or_write_reports(self):
        with (
            patch.object(
                sources.HttpSource, "fetch", side_effect=AssertionError("import made a request")
            ),
            patch.object(
                sources.Source, "probe", side_effect=AssertionError("import checked access")
            ),
            patch.object(Path, "write_text", side_effect=AssertionError("import wrote a report")),
        ):
            reloaded = importlib.reload(source_report)
            self.assertTrue(callable(reloaded.main))

    def run_report(
        self, *, fail_source=None, parser_available=True, previous=False, malformed_previous=False
    ):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            storage = cli.storage(root / "data")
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

            def remote(self, *, url=None, params=None):
                source = self.id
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
                return sources.Sample(payload, "text/plain", "fixture.test")

            if previous:
                path = storage / "provenance/mp-access-check.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(
                    "not JSON"
                    if malformed_previous
                    else json.dumps(
                        {"checked_at": "fixture-time", "scope_limits": ["metadata only"]}
                    )
                )
            find_spec = importlib.util.find_spec
            with (
                patch.object(config, "storage_root", return_value=storage),
                patch.object(cli, "storage", return_value=storage),
                patch.object(cli, "PUBLIC_SAMPLES", pins),
                patch.object(sources.HttpSource, "fetch", autospec=True, side_effect=remote),
                patch.object(
                    sources.Source,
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
                self.assertEqual(source_report.main(), 0)
            report = json.loads((storage / "provenance/source-connections.json").read_text())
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
        self.assertTrue(set(sources.CATALOG).issubset(report["sources"]))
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
