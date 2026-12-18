"""Model discovery never fetches checkpoint bytes or implies model readiness."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import cli, config, models, storage, tasks

RELEASE = {
    "tag_name": "fixture-v1",
    "name": "Fixture release",
    "id": 1,
    "published_at": "2026-12-04",
    "html_url": "https://github.com/example/release",
    "assets": [
        {
            "name": "weights.model",
            "id": 42,
            "size": 123456,
            "browser_download_url": "https://github.com/example/weights.model",
            "digest": "sha256:fixture",
            "content_type": "application/octet-stream",
        }
    ],
}
REVISION = "a" * 40


def blob(mode: str = "100644") -> dict:
    return {"path": "weights.pth", "type": "blob", "mode": mode, "sha": "b" * 40, "size": 130}


def serve_tree(entry: dict, path: str = "chgnet/pretrained"):
    return patch.object(models, "tree_directory", return_value=([entry], REVISION, path, {}))


def test_release_browse_requests_metadata_only() -> None:
    with patch.object(models, "get_json", return_value=([RELEASE], {"metadata_only": True})) as get:
        result = models.browse("mace", limit=1)
    assert get.call_args.args == ("mace", "/releases", {"per_page": 1, "page": 1})
    assert not result["weights_downloaded"] and not result["inference_performed"]
    assert result["entries"][0]["assets"][0]["size_bytes"] == 123456


def test_plan_is_explicit_and_never_downloads_the_asset() -> None:
    with patch.object(models, "get_json", return_value=(RELEASE, {})) as get:
        result = models.plan("mace", tag="fixture-v1", asset="weights.model")
    assert get.call_count == 1 and result["artifact"]["asset_id"] == 42
    assert not result["artifact_sha256_verified"] and not result["weights_downloaded"]
    assert result["checkpoint_license"] is None


def test_plan_without_selection_is_rejected_before_any_request() -> None:
    with patch.object(models, "get_json") as get:
        with pytest.raises(ValueError):
            models.plan("mace")
    get.assert_not_called()


def test_plan_for_unknown_asset_is_rejected() -> None:
    with patch.object(models, "get_json", return_value=(RELEASE, {})):
        with pytest.raises(ValueError):
            models.plan("mace", tag="fixture-v1", asset="absent.model")


@pytest.mark.parametrize(
    "route",
    [
        "/contents/weights.model",
        "/git/blobs/" + "a" * 40,
        "/releases/assets/42",
        "/git/trees/HEAD?recursive=1",
    ],
)
def test_content_and_download_routes_are_forbidden(route: str) -> None:
    with patch.object(models.requests, "Session") as session:
        with pytest.raises(ValueError):
            models.get_json("mace", route)
    session.assert_not_called()


@pytest.mark.parametrize("path", ["../x", "/x", "a/../b", "a\\b", "a//b"])
def test_path_traversal_is_rejected(path: str) -> None:
    with pytest.raises(ValueError):
        models.clean_path(path)


@pytest.mark.parametrize("limit", [0, 21])
def test_page_limit_out_of_range_is_rejected(limit: int) -> None:
    with pytest.raises(ValueError):
        models.browse("mace", limit=limit)


def test_directory_browse_reports_pinned_metadata_not_contents() -> None:
    with serve_tree(blob()):
        result = models.browse("chgnet")
    assert result["revision"] == REVISION and "LFS" in result["size_note"]
    assert not result["weights_downloaded"]


def test_file_plan_pins_revision_and_distrusts_lfs_size() -> None:
    with serve_tree(blob(), "chgnet/pretrained/v1"):
        result = models.plan("chgnet", path="v1/weights.pth")
    assert f"/{REVISION}/" in result["artifact"]["download_url"]
    assert "LFS" in result["artifact"]["size_note"]


def test_symlink_is_never_planned() -> None:
    with serve_tree(blob(mode="120000")), pytest.raises(ValueError):
        models.plan("chgnet", path="weights.pth")


def test_saved_plan_never_claims_the_artifact_was_downloaded(tmp_path: Path) -> None:
    with (
        patch.object(config, "storage_root", return_value=tmp_path),
        patch.object(models, "get_json", return_value=(RELEASE, {})),
    ):
        result = models.plan("mace", tag="fixture-v1", asset="weights.model", save=True)
    saved = json.loads(Path(result["plan_file"]).read_text())
    assert not saved["weights_downloaded"] and not saved["artifact_sha256_verified"]
    assert saved["runtime"] is None


class RateLimited:
    """GitHub's answer to too many unauthenticated metadata requests."""

    status_code = 429
    headers: dict[str, str] = {}

    def __enter__(self) -> "RateLimited":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


def test_rate_limited_browse_says_to_retry_later(isolated_settings: Path) -> None:
    with patch.object(models.requests.Session, "get", return_value=RateLimited()):
        with pytest.raises(ValueError, match="retry later"):
            models.get_json("mace", "/releases")


def plan_for_task(capsys: pytest.CaptureFixture) -> dict:
    tasks.create_task(storage.ensure_layout(), "mlip-check")
    with patch.object(models, "get_json", return_value=(RELEASE, {})):
        arguments = ["--tag", "fixture-v1", "--asset", "weights.model", "--task", "mlip-check"]
        assert cli.main(["models", "plan", "mace", *arguments]) == 0
    return json.loads(capsys.readouterr().out)


def test_a_plan_for_a_task_is_saved_inside_the_task(storage_root: Path, capsys) -> None:
    plan_file = Path(plan_for_task(capsys)["plan_file"])
    task = tasks.task_folder(storage.ensure_layout(), "mlip-check")
    assert plan_file.resolve().is_relative_to(task.resolve())


def test_a_plan_for_a_task_is_on_its_record(storage_root: Path, capsys) -> None:
    plan_for_task(capsys)
    entry = tasks.ledger_entries(storage.ensure_layout(), "mlip-check")[-1]
    assert (entry["action"], entry["arguments"]["asset"], len(entry["outputs"])) == (
        "model-plan",
        "weights.model",
        1,
    )
