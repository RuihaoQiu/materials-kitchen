"""Model metadata transport and caching, and pinned directory discovery."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
import requests
from fakes import fake_response

from materials_kitchen import config, models

SECRET = "secret-fixture"
TREE_ROUTE = "/git/trees/" + "a" * 40
REVISION, ROOT_TREE, CHILD_TREE = "a" * 40, "b" * 40, "c" * 40
FIXTURE_REPOSITORY = {
    "repository": "fixture/models",
    "documentation": "https://fixture.test",
    "base_path": "weights",
    "discovery": "directory",
}


@pytest.fixture
def cache_root(tmp_path: Path):
    with patch.object(config, "storage_root", return_value=tmp_path):
        yield tmp_path


def serve(result: requests.Response):
    return patch.object(requests.Session, "get", return_value=result)


def test_immutable_metadata_is_fetched_once_without_redirects(cache_root: Path) -> None:
    with serve(fake_response(b'{"tree":[],"truncated":false}')) as get:
        first, evidence = models.get_json("mace", TREE_ROUTE)
        assert models.get_json("mace", TREE_ROUTE) == (first, evidence)
    get.assert_called_once()
    assert not get.call_args.kwargs["allow_redirects"] and get.call_args.kwargs["stream"]
    assert evidence["metadata_only"]


def test_tampered_cache_is_detected_without_refetching(cache_root: Path) -> None:
    with serve(fake_response(b'{"tree":[],"truncated":false}')) as get:
        models.get_json("mace", TREE_ROUTE)
        cache = next(cache_root.rglob("*.json"))
        saved = json.loads(cache.read_text())
        saved["data"]["tree"].append({"path": "tampered"})
        cache.write_text(json.dumps(saved))
        with pytest.raises(ValueError, match="checksum"):
            models.get_json("mace", TREE_ROUTE)
    assert get.call_count == 1


def test_mutable_release_metadata_is_refreshed(cache_root: Path) -> None:
    with serve(fake_response(b"[]")) as get:
        models.get_json("mace", "/releases")
        models.get_json("mace", "/releases")
    assert get.call_count == 2


@pytest.mark.parametrize("status", [302, 403, 429, 500])
def test_failed_responses_are_sanitized_and_not_cached(cache_root: Path, status: int) -> None:
    result = fake_response(SECRET.encode(), status)
    result.headers["X-RateLimit-Remaining"] = "0"
    with serve(result), pytest.raises(ValueError) as error:
        models.get_json("mace", "/releases")
    assert SECRET not in str(error.value)
    assert not list(cache_root.rglob("*.json"))


def oversized_by_header() -> requests.Response:
    result = fake_response(b"[]")
    result.headers["Content-Length"] = str(models.MAX_BYTES + 1)
    return result


@pytest.mark.parametrize(
    "result",
    [
        oversized_by_header(),
        fake_response(b"x" * (models.MAX_BYTES + 1)),
        fake_response(b"not JSON"),
    ],
    ids=["header-too-large", "body-too-large", "malformed-json"],
)
def test_oversized_or_malformed_metadata_is_rejected_and_not_cached(
    cache_root: Path, result: requests.Response
) -> None:
    with serve(result), pytest.raises(ValueError):
        models.get_json("mace", "/releases")
    assert not list(cache_root.rglob("*.json"))


def test_transport_error_omits_the_underlying_secret(cache_root: Path) -> None:
    failure = requests.exceptions.ProxyError(SECRET)
    with patch.object(requests.Session, "get", side_effect=failure):
        with pytest.raises(ValueError) as error:
            models.get_json("mace")
    assert SECRET not in str(error.value)


def test_repository_identity_is_checked_before_reporting_a_connection() -> None:
    with patch.object(models, "get_json", return_value=({"full_name": "other/repository"}, {})):
        with pytest.raises(ValueError, match="identity"):
            models.repository_info("mace")


def tree_pages() -> dict[str, dict]:
    model = {"path": "model.pth", "type": "blob", "mode": "100644", "sha": "d" * 40, "size": 130}
    return {
        "/commits/HEAD": {"sha": REVISION, "commit": {"tree": {"sha": ROOT_TREE}}},
        "/git/trees/" + ROOT_TREE: {
            "tree": [{"path": "weights", "type": "tree", "sha": CHILD_TREE}]
        },
        "/git/trees/" + CHILD_TREE: {"tree": [model]},
    }


def serve_pages(pages: dict[str, dict]):
    return patch.object(
        models, "get_json", side_effect=lambda provider, suffix: (pages[suffix], {})
    )


def test_tree_walk_pins_the_revision_using_metadata_routes_only() -> None:
    with (
        patch.dict(models.REPOSITORIES, {"fixture": FIXTURE_REPOSITORY}),
        serve_pages(tree_pages()) as get,
    ):
        entries, revision, path, _ = models.tree_directory("fixture")
    assert (revision, path, entries[0]["path"]) == (REVISION, "weights", "model.pth")
    routes = [call.args[1] for call in get.call_args_list]
    assert len(routes) == 3 and all(r.startswith(("/commits/", "/git/trees/")) for r in routes)


@pytest.mark.parametrize(
    "root_tree",
    [{"truncated": True}, {"tree": []}, {"tree": [{"path": "weights", "type": "blob"}]}],
)
def test_truncated_or_missing_directory_metadata_is_rejected(root_tree: dict) -> None:
    pages = tree_pages() | {"/git/trees/" + ROOT_TREE: root_tree}
    with (
        patch.dict(models.REPOSITORIES, {"fixture": FIXTURE_REPOSITORY}),
        serve_pages(pages),
        pytest.raises(ValueError),
    ):
        models.tree_directory("fixture")


def test_directory_pages_list_subdirectories_before_files() -> None:
    entries = [
        {"path": "z.model", "type": "blob", "sha": "b" * 40},
        {"path": "v1", "type": "tree", "sha": "c" * 40},
    ]
    with patch.object(models, "tree_directory", return_value=(entries, REVISION, "weights", {})):
        first = models.browse("chgnet", limit=1)
        second = models.browse("chgnet", limit=1, page=2)
    assert (first["entries"][0]["kind"], first["next_page"]) == ("directory", 2)
    assert second["next_page"] is None and not second["weights_downloaded"]


@pytest.mark.parametrize(
    "options", [{"path": "weights"}, {"ref": "revision"}, {"page": 0}, {"page": 101}]
)
def test_release_repository_rejects_directory_options(options: dict) -> None:
    with patch.object(models, "get_json") as get:
        with pytest.raises(ValueError):
            models.browse("mace", **options)
    get.assert_not_called()


def test_saved_plan_lands_in_configured_storage_without_weights(storage_root: Path) -> None:
    release = {
        "tag_name": "fixture",
        "id": 1,
        "html_url": "https://fixture.test",
        "assets": [
            {
                "name": "weights.model",
                "id": 2,
                "size": 100,
                "browser_download_url": "https://fixture.test/weights",
            }
        ],
    }
    with patch.object(models, "get_json", return_value=(release, {})):
        result = models.plan("mace", tag="fixture", asset="weights.model", save=True)
    plan = Path(result["plan_file"])
    assert plan.is_relative_to(storage_root / "models/plans")
    assert not json.loads(plan.read_text())["weights_downloaded"]
    assert not list(storage_root.rglob("*.model"))
