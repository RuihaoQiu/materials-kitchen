"""Tasks as recipes: attempts, lineage and an append-only ledger of kitchen actions."""

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import cli, sources, storage, tasks
from materials_kitchen.paths import FIXTURES_DIR

TASK = "sio2-fixture"
NOTES = ("plan.md", "decisions.md", "report.md")


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK, goal="fixture goal")
    return root


def run(capsys: pytest.CaptureFixture, *arguments: str) -> dict:
    assert cli.main(list(arguments)) == 0
    return json.loads(capsys.readouterr().out)


def run_expecting_usage_error(capsys: pytest.CaptureFixture, *arguments: str) -> str:
    with pytest.raises(SystemExit) as stopped:
        cli.main(list(arguments))
    assert stopped.value.code == cli.USAGE_ERROR
    return capsys.readouterr().err


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def actions(root: Path) -> list[tuple[str, int | None]]:
    return [(entry["action"], entry["attempt"]) for entry in tasks.ledger_entries(root, TASK)]


@pytest.mark.parametrize("task_id", ["../escape", "", "a/b", "a b", "x" * 81])
def test_unsafe_task_ids_are_rejected(storage_root: Path, task_id: str) -> None:
    with pytest.raises(ValueError):
        tasks.create_task(storage.ensure_layout(), task_id)


def test_new_task_has_notes_goal_and_first_attempt(root: Path) -> None:
    folder = tasks.task_folder(root, TASK)
    assert all((folder / name).exists() for name in NOTES)
    assert tasks.summary(root, TASK)["goal"] == "fixture goal"
    assert actions(root) == [("task", None), ("attempt", 1)]


@pytest.mark.parametrize(
    ("note", "section"),
    [
        ("plan.md", "## Acceptance criteria"),
        ("decisions.md", "| Setting | Value | Reason | Evidence | How to check |"),
        ("report.md", "## Kitchen feedback"),
    ],
)
def test_new_task_notes_prompt_for_criteria_evidence_and_feedback(
    root: Path, note: str, section: str
) -> None:
    assert section in (tasks.task_folder(root, TASK) / note).read_text(encoding="utf-8")


def test_existing_task_is_never_overwritten(root: Path) -> None:
    plan = tasks.task_folder(root, TASK) / "plan.md"
    plan.write_text("preserve")
    with pytest.raises(FileExistsError):
        tasks.create_task(root, TASK)
    assert plan.read_text() == "preserve"


def test_recook_links_parent_with_change_and_reason(root: Path) -> None:
    number = tasks.create_attempt(root, TASK, change="ENCUT 520", reason="forces not converged")
    attempt = tasks.summary(root, TASK)["attempts"][-1]
    assert (number, attempt["derived_from"]) == (2, 1)
    assert (attempt["change"], attempt["reason"]) == ("ENCUT 520", "forces not converged")


def test_recook_can_branch_from_an_earlier_attempt(root: Path) -> None:
    tasks.create_attempt(root, TASK, change="a", reason="r")
    tasks.create_attempt(root, TASK, change="b", reason="r", derived_from=1)
    assert [a["derived_from"] for a in tasks.summary(root, TASK)["attempts"]] == [None, 1, 1]


@pytest.mark.parametrize(("change", "reason"), [("", "why"), ("what", " ")])
def test_recook_without_change_and_reason_is_rejected(root: Path, change: str, reason: str):
    with pytest.raises(ValueError):
        tasks.create_attempt(root, TASK, change=change, reason=reason)


def test_recook_from_a_missing_attempt_is_rejected(root: Path) -> None:
    with pytest.raises(ValueError, match="no attempt 7"):
        tasks.create_attempt(root, TASK, change="a", reason="r", derived_from=7)


def test_ledger_is_append_only(root: Path) -> None:
    ledger = tasks.task_folder(root, TASK) / tasks.LEDGER
    before = ledger.read_bytes()
    tasks.record(root, TASK, 1, "fixture-action")
    assert ledger.read_bytes().startswith(before)
    assert actions(root)[-1] == ("fixture-action", 1)


def test_prepare_with_task_writes_into_the_attempt_and_logs_checksums(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    structure = FIXTURES_DIR / "structure.extxyz"
    result = run(capsys, "prepare", "vasp", str(structure), "--task", TASK)
    output = Path(result["template_directory"])
    assert output == tasks.attempt_folder(root, TASK, 1) / "inputs" / "vasp"
    entry = tasks.ledger_entries(root, TASK)[-1]
    assert entry["inputs"][0]["sha256"] == hashlib.sha256(structure.read_bytes()).hexdigest()
    for record in entry["outputs"]:
        assert hashlib.sha256((root / record["path"]).read_bytes()).hexdigest() == record["sha256"]


def test_prepare_with_task_refuses_an_outside_output_folder(
    root: Path, tmp_path_factory, capsys: pytest.CaptureFixture
) -> None:
    elsewhere = tmp_path_factory.mktemp("elsewhere") / "vasp"
    structure = str(FIXTURES_DIR / "structure.extxyz")
    run_expecting_usage_error(capsys, "prepare", "vasp", structure, str(elsewhere), "--task", TASK)
    assert not elsewhere.exists()


def write_agent_inputs(root: Path) -> Path:
    folder = tasks.attempt_folder(root, TASK, 1) / "inputs" / "vasp"
    folder.mkdir(parents=True)
    (folder / "INCAR").write_text("ENCUT = 600\n")
    (folder / "KPOINTS").write_text("Gamma 8 8 8\n")
    return folder


def test_record_logs_agent_written_files_with_checksums(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    incar = write_agent_inputs(root) / "INCAR"
    run(capsys, "attempt", "record", TASK, str(incar))
    entry = tasks.ledger_entries(root, TASK)[-1]
    assert (entry["action"], entry["attempt"]) == ("record", 1)
    assert entry["outputs"] == [
        {"path": f"tasks/{TASK}/attempts/1/inputs/vasp/INCAR", "sha256": sha256(b"ENCUT = 600\n")}
    ]


def test_record_of_a_folder_lists_every_file_in_it(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    folder = write_agent_inputs(root)
    run(capsys, "attempt", "record", TASK, str(folder))
    names = [
        Path(record["path"]).name for record in tasks.ledger_entries(root, TASK)[-1]["outputs"]
    ]
    assert names == ["INCAR", "KPOINTS"]


def test_record_can_target_an_earlier_attempt(root: Path, capsys: pytest.CaptureFixture) -> None:
    incar = write_agent_inputs(root) / "INCAR"
    run(capsys, "attempt", "new", TASK, "--change", "c", "--reason", "r")
    run(capsys, "attempt", "record", TASK, str(incar), "--attempt", "1")
    assert actions(root)[-1] == ("record", 1)


def test_record_refuses_files_outside_the_task(
    root: Path, tmp_path_factory, capsys: pytest.CaptureFixture
) -> None:
    inside = write_agent_inputs(root) / "INCAR"
    outside = tmp_path_factory.mktemp("elsewhere") / "INCAR"
    outside.write_text("ENCUT = 400\n")
    error = run_expecting_usage_error(capsys, "attempt", "record", TASK, str(inside), str(outside))
    assert "outside task" in error and actions(root)[-1] == ("attempt", 1)


def test_record_refuses_a_missing_file(root: Path, capsys: pytest.CaptureFixture) -> None:
    missing = tasks.attempt_folder(root, TASK, 1) / "inputs" / "INCAR"
    error = run_expecting_usage_error(capsys, "attempt", "record", TASK, str(missing))
    assert "does not exist" in error and actions(root)[-1] == ("attempt", 1)


def save_fixture_bundle(capsys: pytest.CaptureFixture) -> Path:
    sample = sources.Sample(b"fixture response", "application/json", "fixture.test")
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        result = run(capsys, "source", "nist", "--param", "q=Si", "--save", "--task", TASK)
    return Path(result["bundle"])


def test_prepare_links_its_structure_to_the_source_bundle_it_came_from(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_fixture_bundle(capsys)
    structure = str(FIXTURES_DIR / "structure.extxyz")
    run(capsys, "prepare", "vasp", structure, "--derived-from", str(bundle), "--task", TASK)
    source_entry, prepare_entry = tasks.ledger_entries(root, TASK)[-2:]
    assert source_entry["outputs"][0] in prepare_entry["inputs"]


def test_prepare_refuses_a_bundle_whose_artifact_no_longer_matches_its_provenance(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    bundle = save_fixture_bundle(capsys)
    (bundle / "artifact").write_bytes(b"edited after retrieval")
    structure = str(FIXTURES_DIR / "structure.extxyz")
    error = run_expecting_usage_error(
        capsys, "prepare", "vasp", structure, "--derived-from", str(bundle), "--task", TASK
    )
    assert "provenance" in error
    assert actions(root)[-1] == ("source", 1)


def test_prepare_refuses_a_folder_that_is_not_a_saved_bundle(
    root: Path, tmp_path_factory, capsys: pytest.CaptureFixture
) -> None:
    folder = tmp_path_factory.mktemp("not-a-bundle")
    structure = str(FIXTURES_DIR / "structure.extxyz")
    run_expecting_usage_error(
        capsys, "prepare", "vasp", structure, "--derived-from", str(folder), "--task", TASK
    )
    assert actions(root)[-1] == ("attempt", 1)


@pytest.mark.parametrize(
    "options", [("--task", "missing-task"), ("--task", TASK, "--attempt", "9"), ("--attempt", "1")]
)
def test_unknown_task_or_attempt_fails_before_any_work(
    root: Path, capsys: pytest.CaptureFixture, options: tuple[str, ...]
) -> None:
    with patch.object(sources.HttpSource, "fetch", side_effect=AssertionError("fetched")):
        run_expecting_usage_error(capsys, "source", "nist", "--save", *options)
    assert actions(root) == [("task", None), ("attempt", 1)]


def test_saved_source_is_logged_without_query_secrets(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    sample = sources.Sample(b"fixture", "text/plain", "fixture.test")
    url = "https://raw.githubusercontent.com/repo/file?token=secret-fixture"
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        run(capsys, "source", "nep", "--url", url, "--save", "--task", TASK)
        run(
            capsys,
            "source",
            "nist",
            "--param",
            "api_key=secret-fixture",
            "--param",
            "q=Si",
            "--save",
            "--task",
            TASK,
        )
    ledger = (tasks.task_folder(root, TASK) / tasks.LEDGER).read_text()
    assert "secret-fixture" not in ledger
    entry = tasks.ledger_entries(root, TASK)[-1]
    assert entry["arguments"]["params"] == {"api_key": cli.REDACTED, "q": "Si"}
    assert entry["outputs"][0]["sha256"] == hashlib.sha256(b"fixture").hexdigest()


def test_unsaved_source_cannot_be_recorded(root: Path, capsys: pytest.CaptureFixture) -> None:
    assert "--save" in run_expecting_usage_error(capsys, "source", "nist", "--task", TASK)


def test_inspection_records_the_file_and_the_reported_facts(
    root: Path, capsys: pytest.CaptureFixture
) -> None:
    run(capsys, "attempt", "new", TASK, "--change", "longer run", "--reason", "fixture")
    result = run(capsys, "inspect-output", "vasp", str(FIXTURES_DIR / "vasp.out"), "--task", TASK)
    entry = tasks.ledger_entries(root, TASK)[-1]
    assert (entry["action"], entry["attempt"], entry["result"]) == ("inspect-output", 2, result)


def test_commands_without_task_leave_no_ledger(storage_root: Path, capsys) -> None:
    run(capsys, "inspect-output", "vasp", str(FIXTURES_DIR / "vasp.out"))
    assert not list(storage_root.rglob(tasks.LEDGER))


def test_task_show_lists_each_attempt_with_its_actions(root: Path, capsys) -> None:
    run(capsys, "attempt", "new", TASK, "--change", "ENCUT 520", "--reason", "forces")
    run(capsys, "inspect-nep", str(FIXTURES_DIR / "nep.header"), "--task", TASK)
    summary = run(capsys, "task", "show", TASK)
    assert [(a["number"], a["actions"]) for a in summary["attempts"]] == [
        (1, ["attempt"]),
        (2, ["attempt", "inspect-nep"]),
    ]
