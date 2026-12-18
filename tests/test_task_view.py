"""What the live page shows about a task, read from its ledger, notes and files."""

from pathlib import Path

import pytest

from materials_kitchen import attempts, cli, storage, task_view, tasks

TASK = "view-fixture"
USAGE = {"core_hours_used": 0.309, "core_hours_requested": 1.33, "run_seconds": 139.0}
SUBMIT = {"queue": "q", "cores": 8, "wall_minutes": 10, "core_hours": 1.33, "script": "job.lsf"}


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK, goal="lattice constant")
    return root


def write_input(root: Path, name: str, text: str, attempt: int = 1) -> Path:
    path = tasks.attempt_folder(root, TASK, attempt) / "inputs" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def submit(root: Path, attempt: int = 1) -> None:
    result = {"job_id": "42", "remote_dir": "/runs", "potcars": []}
    tasks.record(root, TASK, attempt, "submit", arguments=SUBMIT, result=result)


def stage(root: Path) -> str:
    return task_view.view(root, TASK)["stage"]


def test_a_new_task_is_planning(root: Path) -> None:
    assert stage(root) == "planning"


def test_a_task_with_prepared_inputs_is_preparing(root: Path) -> None:
    tasks.record(root, TASK, 1, "prepare")
    assert stage(root) == "preparing"


def test_a_submitted_job_is_running_until_its_outputs_are_collected(root: Path) -> None:
    submit(root)
    before = stage(root)
    tasks.record(root, TASK, 1, "collect")
    assert (before, stage(root)) == ("running", "analysing")


def test_reading_a_running_job_does_not_end_the_running_stage(root: Path) -> None:
    submit(root)
    tasks.record(root, TASK, 1, "remote-read")
    tasks.record(root, TASK, 1, "record")
    assert stage(root) == "running"


def test_a_cancelled_job_is_not_running(root: Path) -> None:
    submit(root)
    tasks.record(root, TASK, 1, "cancel")
    assert stage(root) == "cancelled"


def test_a_judged_attempt_without_a_report_is_not_finished(root: Path) -> None:
    attempts.record_outcome(root, TASK, 1, "passed", "all criteria met")
    assert stage(root) == "judged"


def test_a_judged_task_with_a_report_is_finished(root: Path) -> None:
    attempts.record_outcome(root, TASK, 1, "passed", "all criteria met")
    (tasks.task_folder(root, TASK) / "report.md").write_text("# Report\n\na0 = 4.04\n")
    assert stage(root) == "finished"


def test_a_recook_after_a_report_puts_the_task_back_to_work(root: Path) -> None:
    attempts.record_outcome(root, TASK, 1, "failed", "mesh not converged")
    (tasks.task_folder(root, TASK) / "report.md").write_text("# Report\n\nfirst result\n")
    attempts.recook(root, TASK, change="denser mesh", reason="not converged")
    assert stage(root) == "planning"


def test_core_hours_add_up_over_attempts(root: Path) -> None:
    attempts.recook(root, TASK, change="denser mesh", reason="not converged")
    for number in (1, 2):
        tasks.record(root, TASK, number, "usage", result=USAGE)
    assert task_view.view(root, TASK)["core_hours_used"] == 0.618


def test_a_failed_attempt_is_listed_as_a_problem_and_marked_followed_up(root: Path) -> None:
    attempts.record_outcome(root, TASK, 1, "failed", "mesh not converged")
    attempts.recook(root, TASK, change="denser mesh", reason="not converged")
    problems = task_view.view(root, TASK)["problems"]
    assert problems == [{"attempt": 1, "text": "mesh not converged", "followed_up": True}]


def test_a_recook_names_the_source_its_inputs_came_from(root: Path) -> None:
    tasks.record(root, TASK, 1, "source", arguments={"source": "mp", "identifier": "mp-134"})
    attempts.recook(root, TASK, change="denser mesh", reason="not converged")
    sources = task_view.view(root, TASK)["attempts"][1]["sources"]
    assert [(s["source"], s["identifier"], s["attempt"]) for s in sources] == [("mp", "mp-134", 1)]


def test_a_saved_search_shows_the_source_name_and_its_search_terms(root: Path) -> None:
    params = {"_fields": "material_id,structure", "_limit": "100", "chemsys": "Ti-Al"}
    identifier = "_fields=material_id,structure&_limit=100&chemsys=Ti-Al"
    arguments = {"source": "mp", "identifier": identifier, "params": params}
    tasks.record(root, TASK, 1, "source", arguments=arguments)
    source = task_view.view(root, TASK)["attempts"][0]["sources"][0]
    assert (source["name"], source["terms"]) == ("Materials Project", {"chemsys": "Ti-Al"})


def test_equal_input_files_are_shown_once_with_their_folders(root: Path) -> None:
    write_input(root, "vasp/a/INCAR", "ENCUT = 520\n")
    write_input(root, "vasp/b/INCAR", "ENCUT = 520\n")
    write_input(root, "vasp/c/INCAR", "ENCUT = 650\n")
    files = task_view.view(root, TASK)["attempts"][0]["inputs"]
    assert [(f["name"], f["path"], f["copies"]) for f in files] == [
        ("INCAR", "vasp/a/INCAR", 2),
        ("INCAR", "vasp/c/INCAR", 1),
    ]


def test_a_long_file_is_cut_and_says_so(root: Path) -> None:
    write_input(root, "lammps/structure.data", "x" * (task_view.TEXT_LIMIT_BYTES + 1))
    shown = task_view.file_text(root, TASK, 1, "inputs", "lammps/structure.data")
    assert (len(shown["text"]), shown["cut"]) == (task_view.TEXT_LIMIT_BYTES, True)


@pytest.mark.parametrize("path", ["../attempt.json", "/etc/hosts", "missing"])
def test_only_files_inside_the_folder_are_read(root: Path, path: str) -> None:
    with pytest.raises(ValueError):
        task_view.file_text(root, TASK, 1, "inputs", path)


def test_a_link_out_of_the_folder_is_not_followed(root: Path, tmp_path: Path) -> None:
    secret = tmp_path / "secret.txt"
    secret.write_text("private")
    (tasks.attempt_folder(root, TASK, 1) / "inputs" / "link").symlink_to(secret)
    with pytest.raises(ValueError):
        task_view.file_text(root, TASK, 1, "inputs", "link")


def test_a_licensed_potcar_is_never_shown(root: Path) -> None:
    write_input(root, "vasp/POTCAR", "licensed data")
    with pytest.raises(ValueError):
        task_view.file_text(root, TASK, 1, "inputs", "vasp/POTCAR")


def test_the_task_list_puts_the_latest_work_first(root: Path) -> None:
    tasks.create_task(root, "newer")
    assert [row["task"] for row in task_view.task_list(root)] == ["newer", TASK]


def drop(root: Path, reason: str = "too costly for a demo") -> None:
    assert cli.main(["task", "drop", TASK, "--reason", reason]) == 0


def test_a_dropped_task_shows_as_dropped_whatever_its_attempt_reached(root: Path, capsys) -> None:
    tasks.record(root, TASK, 1, "prepare")
    drop(root)
    assert stage(root) == "dropped"


def test_a_dropped_task_shows_the_owners_reason(root: Path, capsys) -> None:
    drop(root, "too costly for a demo")
    assert task_view.view(root, TASK)["dropped"]["reason"] == "too costly for a demo"


def test_dropping_a_task_needs_a_reason(root: Path, capsys) -> None:
    with pytest.raises(SystemExit):
        drop(root, " ")
    assert stage(root) == "planning"
