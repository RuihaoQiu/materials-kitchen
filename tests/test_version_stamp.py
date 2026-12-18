"""The version stamp: which MK commit and which house rules, briefs and skills an attempt had."""

import subprocess
from pathlib import Path

import pytest

from materials_kitchen import attempts, storage, tasks, version_stamp
from materials_kitchen.paths import PROJECT_ROOT

TASK = "stamp-fixture"
SKILL = ".agents/skills/example/SKILL.md"


def git(folder: Path, *arguments: str) -> str:
    identity = ("-c", "user.name=test", "-c", "user.email=test@example.com")
    command = ["git", *identity, "-c", "commit.gpgsign=false", *arguments]
    return subprocess.run(command, cwd=folder, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    folder = tmp_path / "checkout"
    (folder / SKILL).parent.mkdir(parents=True)
    (folder / SKILL).write_text("first rule\n", encoding="utf-8")
    (folder / "AGENTS.md").write_text("house rules\n", encoding="utf-8")
    git(folder, "init", "--quiet")
    git(folder, "add", ".")
    git(folder, "commit", "--quiet", "-m", "first")
    return folder


@pytest.fixture
def root(storage_root: Path) -> Path:
    root = storage.ensure_layout()
    tasks.create_task(root, TASK)
    return root


def test_a_clean_checkout_is_stamped_with_its_commit(checkout: Path) -> None:
    stamp = version_stamp.version_stamp(checkout)
    assert (stamp["commit"], stamp["dirty"]) == (git(checkout, "rev-parse", "HEAD").strip(), False)


def test_an_uncommitted_skill_edit_marks_the_stamp_dirty(checkout: Path) -> None:
    (checkout / SKILL).write_text("changed rule\n", encoding="utf-8")
    assert version_stamp.version_stamp(checkout)["dirty"] is True


def test_an_uncommitted_skill_edit_changes_the_guidance_digest(checkout: Path) -> None:
    before = version_stamp.version_stamp(checkout)["guidance_sha256"]
    (checkout / SKILL).write_text("changed rule\n", encoding="utf-8")
    assert version_stamp.version_stamp(checkout)["guidance_sha256"] != before


def test_a_change_outside_the_guidance_keeps_the_guidance_digest(checkout: Path) -> None:
    before = version_stamp.version_stamp(checkout)["guidance_sha256"]
    (checkout / "README.md").write_text("docs only\n", encoding="utf-8")
    assert version_stamp.version_stamp(checkout)["guidance_sha256"] == before


def test_a_folder_that_is_no_checkout_has_no_commit(tmp_path: Path) -> None:
    (tmp_path / "AGENTS.md").write_text("house rules\n", encoding="utf-8")
    stamp = version_stamp.version_stamp(tmp_path)
    assert (stamp["commit"], stamp["dirty"]) == (None, None)


def test_a_new_task_shows_the_stamp_on_its_first_attempt(root: Path) -> None:
    shown = tasks.summary(root, TASK)["attempts"][0]["kitchen"]
    assert shown["guidance_sha256"] == version_stamp.version_stamp(PROJECT_ROOT)["guidance_sha256"]


def test_a_recook_is_stamped_in_the_ledger(root: Path) -> None:
    number = attempts.recook(root, TASK, change="denser mesh", reason="not converged")
    entry = next(
        e
        for e in tasks.ledger_entries(root, TASK)
        if (e["action"], e["attempt"]) == ("attempt", number)
    )
    assert entry["result"]["kitchen"].keys() == {"commit", "dirty", "guidance_sha256"}
