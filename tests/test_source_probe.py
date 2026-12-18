"""Readiness probes report pending, failed, partial and verified states as data."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import compute, sources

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


REMOTE_ROOT = "/work/fixture/mk"


def remote_potcars(count: str, root: str = REMOTE_ROOT) -> tuple[dict, list]:
    """Probe vasp-potcar against a remote root; return the result and the remote commands run."""
    os.environ.update({"MATERIALS_COMPUTE_SSH": "fixture", "MATERIALS_REMOTE_ROOT": root})
    listed = {"status": "verified read-only", "rows": [count]}
    with patch.object(compute, "remote_read", return_value=listed) as remote:
        result = sources.get("vasp-potcar").probe()
    return result, [call.args[1] for call in remote.call_args_list]


def test_remote_potcar_library_is_counted_under_the_remote_root(isolated_settings: Path) -> None:
    result, commands = remote_potcars("334")
    assert result["status"] == "verified remote directory"
    assert f"{REMOTE_ROOT}/library/potcars" in commands[0][-1]


def test_empty_remote_potcar_library_is_pending(isolated_settings: Path) -> None:
    result, _ = remote_potcars("0")
    assert result["status"] == "pending"


@pytest.mark.parametrize("root", ["work/mk", "/work/mk;rm", "/work/../etc", "/work/my mk"])
def test_unsafe_remote_root_fails_without_running(isolated_settings: Path, root: str) -> None:
    result, commands = remote_potcars("334", root)
    assert (result["status"], commands) == ("failed", [])


def test_local_potcar_folder_takes_precedence_over_remote(isolated_settings: Path) -> None:
    (isolated_settings / "POTCAR").write_text("fixture placeholder")
    os.environ["VASP_PP_PATH"] = str(isolated_settings)
    _, commands = remote_potcars("334")
    assert commands == []
