"""Readiness probes report pending, failed, partial and verified states as data."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import sources

MP_RECORDS = b'{"data":[{"material_id":"fixture","formula_pretty":"Si"}]}'


def text_sample(payload: bytes) -> sources.Sample:
    return sources.Sample(payload, "text/plain", "fixture.test")


@pytest.mark.parametrize(
    ("outcome", "status"),
    [
        (sources.Pending("configure fixture"), "pending"),
        (ValueError("fixture failed"), "failed"),
        (text_sample(MP_RECORDS), "verified sample"),
    ],
)
def test_probe_maps_outcomes_to_statuses(outcome: object, status: str) -> None:
    effect = (
        {"side_effect": outcome} if isinstance(outcome, Exception) else {"return_value": outcome}
    )
    with patch.object(sources.HttpSource, "fetch", **effect):
        assert sources.get("mp").probe()["status"] == status


def test_unexpected_errors_report_only_their_type() -> None:
    with patch.object(sources.HttpSource, "fetch", side_effect=KeyError("secret-fixture")):
        assert sources.get("mp").probe() == {"status": "failed", "evidence": "KeyError"}


def test_cp2k_is_partial_when_potentials_are_unavailable() -> None:
    with patch.object(
        sources.HttpSource,
        "fetch",
        side_effect=[text_sample(b"DZVP"), ValueError("missing potential")],
    ):
        assert sources.get("cp2k-data").probe()["status"] == "partial"


def test_cp2k_records_potential_checksum_when_both_files_verify() -> None:
    with patch.object(
        sources.HttpSource, "fetch", side_effect=[text_sample(b"DZVP"), text_sample(b"GTH-PBE")]
    ):
        result = sources.get("cp2k-data").probe()
    assert (result["status"], "potential_sha256" in result) == ("verified sample", True)


def test_potcar_presence_is_checked_without_reading_contents(isolated_settings: Path) -> None:
    os.environ["VASP_PP_PATH"] = str(isolated_settings)
    potcar = sources.get("vasp-potcar")
    assert potcar.probe()["status"] == "pending"
    (isolated_settings / "POTCAR").write_text("fixture placeholder")
    with patch.object(Path, "read_bytes", side_effect=AssertionError("read licensed content")):
        assert potcar.probe()["status"] == "verified directory"
