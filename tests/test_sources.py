"""Offline source regressions. Dummy credentials and intercepted HTTP only."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import requests

from materials_kitchen import config, sources


class CredentialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for context in (
            patch.object(config, "PROJECT_ROOT", self.root),
            patch.dict(os.environ, {}, clear=True),
        ):
            context.start()
            self.addCleanup(context.stop)

    def test_environment_precedes_local_file(self):
        (self.root / ".env").write_text("MP_API_KEY=file-fixture\n")
        os.environ["MP_API_KEY"] = "environment-fixture"
        self.assertEqual(sources.mp_api_key(), "environment-fixture")

    def test_local_quotes_comments_and_no_environment_mutation(self):
        for value in ('"fixture-key" # comment', "'fixture-key'", "fixture-key # comment"):
            (self.root / ".env").write_text("MP_API_KEY=" + value + "\n")
            self.assertEqual(sources.mp_api_key(), "fixture-key")
        self.assertNotIn("MP_API_KEY", os.environ)

    def test_empty_key_never_opens_session(self):
        (self.root / ".env").write_text("MP_API_KEY=\n")
        with patch.object(requests, "Session") as session:
            with self.assertRaises(sources.Pending):
                sources.remote("mp")
            session.assert_not_called()

    def test_malformed_value_is_not_in_error(self):
        (self.root / ".env").write_text('MP_API_KEY="sensitive-fixture\n')
        with self.assertRaises(ValueError) as error:
            sources.mp_api_key()
        self.assertNotIn("sensitive-fixture", str(error.exception))


class QueryTests(unittest.TestCase):
    def test_search_filters_replace_probe_id_but_default_probe_is_preserved(self):
        observed = []

        def fake_send(adapter, request, **kwargs):
            observed.append(parse_qs(urlsplit(request.url).query))
            response = requests.Response()
            response.status_code = 200
            response.headers["Content-Type"] = "application/json"
            response._content = b'{"data":[{"material_id":"fixture","formula_pretty":"SiO2"}]}'
            response._content_consumed = True
            return response

        with (
            patch.object(sources, "mp_api_key", return_value="dummy-key"),
            patch.object(requests.adapters.HTTPAdapter, "send", fake_send),
        ):
            for params in (
                {"formula": "SiO2"},
                {"chemsys": "O-Si"},
                {"elements": "Si,O"},
                {"material_ids": "fixture"},
                None,
            ):
                sources.remote("mp", params=params)
        for query in observed[:3]:
            self.assertNotIn("material_ids", query)
        self.assertEqual(observed[3]["material_ids"], ["fixture"])
        self.assertEqual(observed[4]["material_ids"], ["mp-149"])

    def test_metadata_schema_allows_returned_id_formats(self):
        for ident in ("mp-149", "mp-aaaaaaft"):
            sources.validate(
                "mp",
                json.dumps({"data": [{"material_id": ident, "formula_pretty": "Si"}]}).encode(),
                "application/json",
            )
        for data in (
            [],
            [{"formula_pretty": "Si"}],
            [{"material_id": None, "formula_pretty": "Si"}],
            {"material_id": "mp-149"},
        ):
            with self.assertRaises(ValueError):
                sources.validate("mp", json.dumps({"data": data}).encode(), "application/json")


class FolderTests(unittest.TestCase):
    def test_selected_folder_reads_and_path_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "allowed").mkdir()
            (root / "allowed" / "sample.txt").write_bytes(b"fixture")
            (root / "outside.txt").write_bytes(b"outside")
            with patch.dict(os.environ, {"MATERIALS_UPLOAD_DIR": str(root / "allowed")}):
                self.assertEqual(sources.local_file("uploads", "sample.txt"), b"fixture")
                with self.assertRaises(ValueError):
                    sources.local_file("uploads", "../outside.txt")


if __name__ == "__main__":
    unittest.main()
