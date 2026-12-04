"""Model metadata HTTP/caching and pinned directory discovery regressions."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from fakes import fake_response as response

from materials_kitchen import config, models


class MetadataTransportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        context = patch.object(config, "storage_root", return_value=self.root)
        context.start()
        self.addCleanup(context.stop)

    def test_immutable_cache_reuse_and_corruption_detection(self):
        payload = b'{"tree":[],"truncated":false}'
        with patch.object(requests.Session, "get", return_value=response(payload)) as get:
            first, evidence = models.get_json("mace", "/git/trees/" + "a" * 40)
            second, cached = models.get_json("mace", "/git/trees/" + "a" * 40)
            get.assert_called_once()
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            self.assertTrue(get.call_args.kwargs["stream"])
            self.assertEqual(first, second)
            self.assertEqual(evidence, cached)
            self.assertTrue(evidence["metadata_only"])
            cache = next(self.root.rglob("*.json"))
            saved = json.loads(cache.read_text())
            saved["data"]["tree"].append({"path": "tampered"})
            cache.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, "checksum"):
                models.get_json("mace", "/git/trees/" + "a" * 40)
            self.assertEqual(get.call_count, 1)

    def test_mutable_release_metadata_is_refreshed(self):
        with patch.object(requests.Session, "get", return_value=response(b"[]")) as get:
            models.get_json("mace", "/releases")
            models.get_json("mace", "/releases")
            self.assertEqual(get.call_count, 2)

    def test_http_redirect_rate_limit_and_server_failure_are_not_cached(self):
        for status in (302, 403, 429, 500):
            result = response(b"secret-fixture", status)
            result.headers["X-RateLimit-Remaining"] = "0"
            with (
                self.subTest(status=status),
                patch.object(requests.Session, "get", return_value=result),
            ):
                with self.assertRaises(ValueError) as error:
                    models.get_json("mace", "/releases")
                self.assertNotIn("secret-fixture", str(error.exception))
                self.assertFalse(list(self.root.rglob("*.json")))

    def test_header_and_stream_size_limits_and_malformed_json(self):
        oversized_header = response(b"[]")
        oversized_header.headers["Content-Length"] = "100"
        for result in (oversized_header, response(b"x" * 17), response(b"not JSON")):
            with (
                self.subTest(payload=result.content),
                patch.object(models, "MAX_BYTES", 16),
                patch.object(requests.Session, "get", return_value=result),
            ):
                with self.assertRaises(ValueError):
                    models.get_json("mace", "/releases")
                self.assertFalse(list(self.root.rglob("*.json")))

    def test_transport_error_omits_underlying_secret(self):
        with patch.object(
            requests.Session, "get", side_effect=requests.exceptions.ProxyError("secret-fixture")
        ):
            with self.assertRaises(ValueError) as error:
                models.get_json("mace")
            self.assertNotIn("secret-fixture", str(error.exception))

    def test_repository_identity_is_checked_before_reporting_a_connection(self):
        with patch.object(models, "get_json", return_value=({"full_name": "other/repository"}, {})):
            with self.assertRaisesRegex(ValueError, "identity"):
                models.repository_info("mace")


class TreeDiscoveryTests(unittest.TestCase):
    def fixture(self):
        revision, tree, child = "a" * 40, "b" * 40, "c" * 40
        repository = {
            "repository": "fixture/models",
            "documentation": "https://fixture.test",
            "base_path": "weights",
            "discovery": "directory",
        }
        pages = {
            "/commits/HEAD": {"sha": revision, "commit": {"tree": {"sha": tree}}},
            "/git/trees/" + tree: {"tree": [{"path": "weights", "type": "tree", "sha": child}]},
            "/git/trees/" + child: {
                "tree": [
                    {
                        "path": "model.pth",
                        "type": "blob",
                        "mode": "100644",
                        "sha": "d" * 40,
                        "size": 130,
                    }
                ]
            },
        }
        return repository, pages

    def test_tree_walk_pins_revision_and_fetches_metadata_only(self):
        repository, pages = self.fixture()
        with (
            patch.dict(models.REPOSITORIES, {"fixture": repository}),
            patch.object(
                models,
                "get_json",
                side_effect=lambda provider, suffix: (pages[suffix], {"metadata_only": True}),
            ) as get,
        ):
            entries, revision, path, _ = models.tree_directory("fixture")
            self.assertEqual(revision, "a" * 40)
            self.assertEqual(path, "weights")
            self.assertEqual(entries[0]["path"], "model.pth")
            self.assertEqual(get.call_count, 3)
            self.assertTrue(
                all(
                    call.args[1].startswith(("/commits/", "/git/trees/"))
                    for call in get.call_args_list
                )
            )

    def test_truncated_or_missing_directory_metadata_is_rejected(self):
        for replacement in (
            {"truncated": True},
            {"tree": []},
            {"tree": [{"path": "weights", "type": "blob"}]},
        ):
            repository, pages = self.fixture()
            pages["/git/trees/" + "b" * 40] = replacement
            with (
                self.subTest(replacement=replacement),
                patch.dict(models.REPOSITORIES, {"fixture": repository}),
                patch.object(
                    models,
                    "get_json",
                    side_effect=lambda provider, suffix, pages=pages: (pages[suffix], {}),
                ),
            ):
                with self.assertRaises(ValueError):
                    models.tree_directory("fixture")

    def test_directory_pagination_lists_subdirectories_before_files(self):
        entries = [
            {"path": "z.model", "type": "blob", "sha": "b" * 40},
            {"path": "v1", "type": "tree", "sha": "c" * 40},
        ]
        with patch.object(
            models, "tree_directory", return_value=(entries, "a" * 40, "weights", {})
        ):
            first = models.browse("chgnet", limit=1)
            second = models.browse("chgnet", limit=1, page=2)
            self.assertEqual(first["entries"][0]["kind"], "directory")
            self.assertEqual(first["next_page"], 2)
            self.assertIsNone(second["next_page"])
            self.assertFalse(second["weights_downloaded"])

    def test_release_repository_rejects_directory_options(self):
        with patch.object(models, "get_json") as get:
            for options in ({"path": "weights"}, {"ref": "revision"}, {"page": 0}, {"page": 101}):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    models.browse("mace", **options)
            get.assert_not_called()


class StorageSelectionTests(unittest.TestCase):
    def test_saved_plan_uses_configured_storage_and_keeps_metadata_only(self):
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
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(os.environ, {"MATERIALS_STORAGE_ROOT": temporary}),
            patch.object(models, "get_json", return_value=(release, {})),
        ):
            self.assertEqual(config.storage_root(), Path(temporary))
            result = models.plan("mace", tag="fixture", asset="weights.model", save=True)
            path = Path(result["plan_file"])
            self.assertTrue(path.is_relative_to(Path(temporary) / "models/plans"))
            self.assertFalse(json.loads(path.read_text())["weights_downloaded"])
            self.assertEqual(list(Path(temporary).rglob("*.model")), [])
