"""Model discovery must never fetch checkpoint bytes or imply model readiness."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from materials_kitchen import config, models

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


class DiscoveryTests(unittest.TestCase):
    def test_release_browse_only_requests_metadata(self):
        with patch.object(
            models, "get_json", return_value=([RELEASE], {"metadata_only": True})
        ) as get:
            result = models.browse("mace", limit=1)
        self.assertEqual(get.call_args.args, ("mace", "/releases", {"per_page": 1, "page": 1}))
        self.assertFalse(result["weights_downloaded"])
        self.assertFalse(result["inference_performed"])
        self.assertEqual(result["entries"][0]["assets"][0]["size_bytes"], 123456)

    def test_plan_is_explicit_and_never_downloads_asset(self):
        with patch.object(models, "get_json", return_value=(RELEASE, {})) as get:
            result = models.plan("mace", tag="fixture-v1", asset="weights.model")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(result["artifact"]["asset_id"], 42)
        self.assertFalse(result["artifact_sha256_verified"])
        self.assertIsNone(result["checkpoint_license"])
        self.assertFalse(result["weights_downloaded"])

    def test_missing_selection_and_unknown_asset_rejected(self):
        with patch.object(models, "get_json") as get:
            with self.assertRaises(ValueError):
                models.plan("mace")
            get.assert_not_called()
        with patch.object(models, "get_json", return_value=(RELEASE, {})):
            with self.assertRaises(ValueError):
                models.plan("mace", tag="fixture-v1", asset="absent.model")

    def test_blob_contents_and_download_routes_forbidden(self):
        for route in (
            "/contents/weights.model",
            "/git/blobs/" + ("a" * 40),
            "/releases/assets/42",
            "/git/trees/HEAD?recursive=1",
        ):
            with patch.object(models.requests, "Session") as session:
                with self.assertRaises(ValueError):
                    models.get_json("mace", route)
                session.assert_not_called()

    def test_traversal_and_invalid_limits_rejected(self):
        for path in ("../x", "/x", "a/../b", "a\\b", "a//b"):
            with self.assertRaises(ValueError):
                models.clean_path(path)
        for limit in (0, 21):
            with self.assertRaises(ValueError):
                models.browse("mace", limit=limit)

    def test_directory_browse_reports_pinned_metadata_not_file_contents(self):
        entry = {
            "path": "weights.pth",
            "type": "blob",
            "mode": "100644",
            "sha": "b" * 40,
            "size": 130,
        }
        with patch.object(
            models, "tree_directory", return_value=([entry], "a" * 40, "chgnet/pretrained", {})
        ):
            result = models.browse("chgnet")
        self.assertEqual(result["revision"], "a" * 40)
        self.assertIn("LFS", result["size_note"])
        self.assertFalse(result["weights_downloaded"])

    def test_file_plan_pins_revision_and_does_not_trust_lfs_size(self):
        entry = {
            "path": "weights.pth",
            "type": "blob",
            "mode": "100644",
            "sha": "b" * 40,
            "size": 130,
        }
        with patch.object(
            models, "tree_directory", return_value=([entry], "a" * 40, "chgnet/pretrained/v1", {})
        ):
            result = models.plan("chgnet", path="v1/weights.pth")
        self.assertIn("/" + ("a" * 40) + "/", result["artifact"]["download_url"])
        self.assertIn("LFS", result["artifact"]["size_note"])

    def test_symlink_plan_rejected(self):
        entry = {
            "path": "weights.pth",
            "type": "blob",
            "mode": "120000",
            "sha": "b" * 40,
            "size": 130,
        }
        with patch.object(
            models, "tree_directory", return_value=([entry], "a" * 40, "chgnet/pretrained", {})
        ):
            with self.assertRaises(ValueError):
                models.plan("chgnet", path="weights.pth")

    def test_saved_plan_never_claims_artifact_is_downloaded(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(config, "storage_root", return_value=Path(temp)),
            patch.object(models, "get_json", return_value=(RELEASE, {})),
        ):
            result = models.plan("mace", tag="fixture-v1", asset="weights.model", save=True)
            saved = json.loads(Path(result["plan_file"]).read_text())
            self.assertFalse(saved["weights_downloaded"])
            self.assertFalse(saved["artifact_sha256_verified"])
            self.assertIsNone(saved["runtime"])


if __name__ == "__main__":
    unittest.main()
