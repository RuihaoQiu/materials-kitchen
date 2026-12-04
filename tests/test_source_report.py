"""The source-report workflow, run end to end against tiny synthetic responses."""

import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import pinned, source_report, sources, storage

CIF = (
    b"data_fixture\n_cell_length_a 5\n_cell_length_b 5\n_cell_length_c 5\n"
    b"_cell_angle_alpha 90\n_cell_angle_beta 90\n_cell_angle_gamma 90\n"
    b"_space_group_name_H-M_alt 'P 1'\nloop_\n_atom_site_label\n_atom_site_type_symbol\n"
    b"_atom_site_fract_x\n_atom_site_fract_y\n_atom_site_fract_z\nSi1 Si 0 0 0\n"
)
PINNED_PAYLOADS = {
    "NEP-README.md": b"NEP fixture",
    "BASIS_MOLOPT": b"DZVP fixture",
    "GTH_POTENTIALS": b"GTH-PBE fixture",
}
PAYLOADS = {
    "cod": CIF,
    "materials-cloud": b'{"hits":{"hits":[{"id":"fixture"}]}}',
    "mptrj": b'{"id":23713842,"files":[{"name":"dataset","size":123}]}',
    "published": b'{"data":{"id":"fixture"}}',
    "kim": b'[{"kimcode":"fixture"}]',
    "nist": b"interatomic potential",
    "aflow": b"prototype encyclopedia",
}
PREVIOUS_REPORT = json.dumps({"checked_at": "fixture-time", "scope_limits": ["metadata only"]})


def test_import_starts_no_checks_and_writes_no_report() -> None:
    with (
        patch.object(sources.HttpSource, "fetch", side_effect=AssertionError("request")),
        patch.object(sources.Source, "probe", side_effect=AssertionError("access check")),
        patch.object(Path, "write_text", side_effect=AssertionError("report written")),
    ):
        assert callable(importlib.reload(source_report).main)


def run_report(
    root: Path,
    *,
    fail_source: str | None = None,
    parser_available: bool = True,
    previous_report: str | None = None,
) -> dict:
    """Run the report with fake responses; return it after checking bundles and skipped sources."""
    data = storage.ensure_layout(root / "data")
    pins = {
        name: pinned.PinnedFile(
            "nep" if name == "NEP-README.md" else "cp2k-data",
            "repo/revision/" + name,
            hashlib.sha256(payload).hexdigest(),
        )
        for name, payload in PINNED_PAYLOADS.items()
    }
    seen = []

    def fetch(source: sources.HttpSource, *, url=None, params=None) -> sources.Sample:
        seen.append(source.id)
        if source.id == fail_source:
            raise ValueError("fixture source unavailable")
        if source.id in ("nep", "cp2k-data"):
            payload = PINNED_PAYLOADS[url.rsplit("/", 1)[-1]]
        else:
            payload = PAYLOADS.get(source.id)
        return sources.Sample(payload, "text/plain", "fixture.test")

    if previous_report is not None:
        (data / "provenance/mp-access-check.json").write_text(previous_report)
    real_find_spec = importlib.util.find_spec

    def find_spec(name: str):
        return None if name == "ase" and not parser_available else real_find_spec(name)

    pending = {"status": "pending", "evidence": "fixture access missing"}
    with (
        patch.object(storage, "ensure_layout", return_value=data),
        patch.object(source_report.config, "storage_root", return_value=data),
        patch.object(pinned, "PINNED_FILES", pins),
        patch.object(sources.HttpSource, "fetch", autospec=True, side_effect=fetch),
        patch.object(sources.Source, "probe", return_value=pending),
        patch.object(importlib.util, "find_spec", side_effect=find_spec),
    ):
        assert source_report.main() == 0
    report = json.loads((data / "provenance/source-connections.json").read_text())
    assert not {"mp", "nomad"} & set(seen) and "aflow" not in seen[:-1]
    for result in report["sources"].values():
        if "bundle" in result:
            artifact = Path(result["bundle"]) / "artifact"
            assert hashlib.sha256(artifact.read_bytes()).hexdigest() == result["sha256"]
    return report["sources"]


def test_fresh_clone_reports_every_source_without_claiming_missing_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    report = run_report(tmp_path)
    assert set(sources.CATALOG) <= set(report)
    assert {report[name]["status"] for name in ("mp", "nomad", "aflow")} == {"not checked"}
    assert report["cp2k-data"]["pinned_checksum_verified"] is True
    assert report["cp2k-data"]["pseudopotentials"]["status"] == "verified"
    assert report["mptrj"]["status"] == "metadata verified"
    assert report["cp2k-compute-library"]["status"] == "pending"


def test_one_source_failure_does_not_stop_other_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    report = run_report(tmp_path, fail_source="cod")
    statuses = (report["cod"]["status"], report["nist"]["status"], report["icsd"]["status"])
    assert statuses == ("incomplete", "verified", "pending")


def test_previous_evidence_and_missing_parser_remain_explicit(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    report = run_report(tmp_path, previous_report=PREVIOUS_REPORT, parser_available=False)
    assert report["mp"]["status"] == "previously verified; not retested"
    assert report["mp"]["checked_at"] == "fixture-time"
    assert report["cod"]["status"] == "retrieval verified; parser pending"


def test_unreadable_previous_report_does_not_abort_independent_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    report = run_report(tmp_path, previous_report="not JSON")
    assert (report["mp"]["status"], report["nist"]["status"]) == ("incomplete", "verified")
