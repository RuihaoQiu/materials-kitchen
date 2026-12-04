"""Response validation: representative payloads pass; empty, error and login pages fail."""

import json
from pathlib import Path

import pytest
from ase.io import read, write

from materials_kitchen import sources
from materials_kitchen.paths import FIXTURES_DIR

JSON_SAMPLES = {
    "mp": {"data": [{"material_id": "fixture", "formula_pretty": "Si"}]},
    "aflow": {"fixture": {"compound": "Si"}},
    "nomad": {"data": [{"entry_id": "fixture"}]},
    "materials-cloud": {"hits": {"hits": [{"id": "fixture"}]}},
    "published": {"data": {"id": "fixture"}},
    "kim": [{"kimcode": "fixture"}],
    "icsd": [{"id": "fixture"}],
}
MARKER_SAMPLES = {
    "mptrj": b"MPtrj",
    "nist": b"Interatomic Potential",
    "nep": b"NEP models",
    "cp2k-data": b"DZVP",
}
REJECTED_JSON = {
    "mp": b'{"data":[]}',
    "nomad": b'{"data":[]}',
    "materials-cloud": b'{"hits":{"hits":[]}}',
    "published": b'{"data":{}}',
    "icsd": b'{"error":"login"}',
    "aflow": b"{}",
    "kim": b"[]",
}


def validate(source_id: str, payload: bytes, content_type: str = "text/plain") -> None:
    sources.get(source_id).validate(sources.Sample(payload, content_type, "fixture.test"))


@pytest.mark.parametrize(("source_id", "document"), JSON_SAMPLES.items())
def test_representative_json_is_accepted(source_id: str, document: object) -> None:
    validate(source_id, json.dumps(document).encode(), "application/json")


@pytest.mark.parametrize(("source_id", "payload"), MARKER_SAMPLES.items())
def test_representative_text_is_accepted(source_id: str, payload: bytes) -> None:
    validate(source_id, payload)


def test_cif_with_atoms_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "fixture.cif"
    write(path, read(FIXTURES_DIR / "structure.extxyz"))
    validate("cod", path.read_bytes(), "chemical/x-cif")


@pytest.mark.parametrize(("source_id", "payload"), REJECTED_JSON.items())
def test_empty_or_error_json_is_rejected(source_id: str, payload: bytes) -> None:
    with pytest.raises(ValueError):
        validate(source_id, payload, "application/json")


@pytest.mark.parametrize("source_id", MARKER_SAMPLES)
def test_login_pages_are_rejected(source_id: str) -> None:
    with pytest.raises(ValueError):
        validate(source_id, b"<html>login</html>", "text/html")


@pytest.mark.parametrize(("source_id", "marker"), [("nep", b"NEP"), ("cp2k-data", b"DZVP")])
def test_raw_file_sources_reject_html_even_with_marker(source_id: str, marker: bytes) -> None:
    with pytest.raises(ValueError):
        validate(source_id, marker, "text/html")


@pytest.mark.parametrize("material_id", ["mp-149", "mp-aaaaaaft"])
def test_mp_accepts_returned_id_formats(material_id: str) -> None:
    records = {"data": [{"material_id": material_id, "formula_pretty": "Si"}]}
    validate("mp", json.dumps(records).encode(), "application/json")


@pytest.mark.parametrize(
    "data",
    [
        [{"formula_pretty": "Si"}],
        [{"material_id": None, "formula_pretty": "Si"}],
        {"material_id": "mp-149"},
    ],
)
def test_mp_rejects_malformed_records(data: object) -> None:
    with pytest.raises(ValueError):
        validate("mp", json.dumps({"data": data}).encode(), "application/json")
