"""Files the chef derives from saved bundles (a scan, a series, one file of many structures)."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import cli, sources, storage, tasks

TASK = "derived-fixture"
TITANIUM = "mp-72"
ALUMINIUM = "mp-134"
TIAL = "mp-1953"
# The AlphaID MP now returns for mp-72: 72 in base 26 is "cu" (2, 20).
TITANIUM_ALPHA = "mp-aaaaaacu"


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK)
    return root


def run(capsys: pytest.CaptureFixture, *arguments: str) -> dict:
    assert cli.main(list(arguments)) == 0
    return json.loads(capsys.readouterr().out)


def usage_error(capsys: pytest.CaptureFixture, *arguments: str) -> str:
    with pytest.raises(SystemExit) as stopped:
        cli.main(list(arguments))
    assert stopped.value.code == cli.USAGE_ERROR
    return capsys.readouterr().err


def save_mp(capsys: pytest.CaptureFixture, *material_ids: str) -> str:
    records = [{"material_id": material_id, "formula_pretty": "X"} for material_id in material_ids]
    payload = json.dumps({"data": records, "meta": {}}).encode()
    sample = sources.Sample(payload, "application/json", "api.materialsproject.org")
    param = f"material_ids={','.join(material_ids)}"
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        return run(capsys, "source", "mp", "--param", param, "--save", "--task", TASK)["bundle"]


def save_nist(capsys: pytest.CaptureFixture) -> str:
    sample = sources.Sample(b"lattice constant page", "text/html", "www.ctcms.nist.gov")
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        return run(capsys, "source", "nist", "--param", "q=Al", "--save", "--task", TASK)["bundle"]


def write_structures(root: Path) -> Path:
    path = tasks.attempt_folder(root, TASK, 1) / "inputs" / "structures.extxyz"
    path.write_text("frames written by the chef's script\n")
    return path


def last_entry(root: Path) -> dict:
    return tasks.ledger_entries(root, TASK)[-1]


def test_derived_file_lists_each_bundle_artifact_as_an_input(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundles = [save_mp(capsys, TITANIUM), save_mp(capsys, ALUMINIUM)]
    structures = write_structures(root)
    options = [item for bundle in bundles for item in ("--derived-from", bundle)]
    run(capsys, "attempt", "record", TASK, str(structures), *options)
    artifacts = [Path(bundle) / "artifact" for bundle in bundles]
    expected = [hashlib.sha256(path.read_bytes()).hexdigest() for path in artifacts]
    assert [item["sha256"] for item in last_entry(root)["inputs"]] == expected


def test_named_records_are_logged_under_the_bundle_that_holds_them(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    pair, single = save_mp(capsys, TIAL, ALUMINIUM), save_mp(capsys, TITANIUM)
    structures = write_structures(root)
    run(
        capsys, "attempt", "record", TASK, str(structures),
        "--derived-from", pair, "--derived-from", single, "--record", f"{TIAL},{TITANIUM}",
    )  # fmt: skip
    links = last_entry(root)["arguments"]["derived_from"]
    assert [link["records"] for link in links] == [[TIAL], [TITANIUM]]


def test_a_record_is_logged_as_the_bundle_holds_it(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_mp(capsys, TITANIUM_ALPHA)
    structures = write_structures(root)
    options = ("--derived-from", bundle, "--record", TITANIUM)
    run(capsys, "attempt", "record", TASK, str(structures), *options)
    assert last_entry(root)["arguments"]["derived_from"][0]["records"] == [TITANIUM_ALPHA]


def test_a_bundle_without_records_named_is_linked_whole(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_nist(capsys)
    script = tasks.attempt_folder(root, TASK, 1) / "inputs" / "in.al"
    script.write_text("lattice fcc 4.05\ncreate_atoms 1 box\n")
    run(capsys, "attempt", "record", TASK, str(script), "--derived-from", bundle)
    link = last_entry(root)["arguments"]["derived_from"][0]
    assert (link["source"], "records" in link) == ("nist", False)


def test_a_record_no_named_bundle_holds_is_refused(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_mp(capsys, TITANIUM)
    structures = write_structures(root)
    options = ("--derived-from", bundle, "--record", ALUMINIUM)
    error = usage_error(capsys, "attempt", "record", TASK, str(structures), *options)
    assert f"holds {ALUMINIUM}" in error and last_entry(root)["action"] == "source"


def test_a_named_bundle_holding_none_of_the_records_is_refused(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    titanium, aluminium = save_mp(capsys, TITANIUM), save_mp(capsys, ALUMINIUM)
    structures = write_structures(root)
    options = ("--derived-from", titanium, "--derived-from", aluminium, "--record", TITANIUM)
    error = usage_error(capsys, "attempt", "record", TASK, str(structures), *options)
    assert f"{aluminium} holds none" in error and last_entry(root)["action"] == "source"


def test_records_without_a_materials_project_bundle_are_refused(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_nist(capsys)
    structures = write_structures(root)
    options = ("--derived-from", bundle, "--record", TITANIUM)
    error = usage_error(capsys, "attempt", "record", TASK, str(structures), *options)
    assert "Materials Project" in error and last_entry(root)["action"] == "source"


def test_records_without_a_bundle_are_refused(root: Path, capsys: pytest.CaptureFixture) -> None:
    structures = write_structures(root)
    error = usage_error(capsys, "attempt", "record", TASK, str(structures), "--record", TITANIUM)
    assert "--derived-from" in error and last_entry(root)["action"] == "attempt"


def test_a_bundle_changed_since_it_was_saved_is_refused(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_mp(capsys, TITANIUM)
    (Path(bundle) / "artifact").write_bytes(b"edited after retrieval")
    structures = write_structures(root)
    error = usage_error(
        capsys, "attempt", "record", TASK, str(structures), "--derived-from", bundle
    )
    assert "provenance" in error and last_entry(root)["action"] == "source"
