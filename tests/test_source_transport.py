"""Bounded HTTP, credential scoping and source-format contracts."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import requests

import suppliers


def response(payload=b"fixture", status=200, content_type="text/plain"):
    result = requests.Response()
    result.status_code = status
    result.headers["Content-Type"] = content_type
    result._content = payload
    result._content_consumed = True
    result.url = "https://fixture.test/metadata"
    return result


class HttpTests(unittest.TestCase):
    def test_get_is_streamed_and_bounded_with_no_implicit_redirects(self):
        def send(adapter, prepared, **options):
            self.assertEqual(prepared.method, "GET")
            self.assertEqual(options["timeout"], (8, 12))
            self.assertTrue(options["stream"])
            return response(b"fixture")

        with patch.object(requests.adapters.HTTPAdapter, "send", send):
            payload, content_type, host = suppliers.remote("nist")
        self.assertEqual(payload, b"fixture")
        self.assertEqual(content_type, "text/plain")
        self.assertEqual(host, "www.ctcms.nist.gov")

    def test_status_failures_never_follow_redirect_or_echo_response_secrets(self):
        for status in (301, 302, 401, 403, 429, 500):
            with (
                self.subTest(status=status),
                patch.object(
                    requests.adapters.HTTPAdapter,
                    "send",
                    return_value=response(b"secret-fixture", status),
                ) as send,
            ):
                with self.assertRaises(ValueError) as error:
                    suppliers.remote("nist")
                self.assertIn(str(status), str(error.exception))
                self.assertNotIn("secret-fixture", str(error.exception))
                self.assertEqual(send.call_count, 1)

    def test_oversized_response_and_broken_stream_fail_closed(self):
        with (
            patch.object(suppliers, "MAX_BYTES", 8),
            patch.object(requests.adapters.HTTPAdapter, "send", return_value=response(b"x" * 9)),
        ):
            with self.assertRaisesRegex(ValueError, "bounded"):
                suppliers.remote("nist")
        broken = response()
        broken.iter_content = lambda size: (_ for _ in ()).throw(
            requests.exceptions.ChunkedEncodingError("secret-fixture")
        )
        with patch.object(requests.adapters.HTTPAdapter, "send", return_value=broken):
            with self.assertRaises(ValueError) as error:
                suppliers.remote("nist")
            self.assertIn("stream failed", str(error.exception))
            self.assertNotIn("secret-fixture", str(error.exception))

    def test_transport_errors_are_sanitized(self):
        failures = [
            requests.exceptions.ProxyError("403 denied secret-fixture"),
            requests.exceptions.ProxyError("secret-fixture"),
            requests.exceptions.SSLError("secret-fixture"),
            requests.exceptions.Timeout("secret-fixture"),
        ]
        for failure in failures:
            with (
                self.subTest(failure=type(failure).__name__),
                patch.object(requests.adapters.HTTPAdapter, "send", side_effect=failure),
            ):
                with self.assertRaises(ValueError) as error:
                    suppliers.remote("nist")
                self.assertNotIn("secret-fixture", str(error.exception))

    def test_unapproved_hosts_and_credentialed_url_overrides_never_send(self):
        cases = [
            ("nist", "http://www.ctcms.nist.gov/file"),
            ("nist", "https://user:secret@www.ctcms.nist.gov/file"),
            ("nist", "https://evil.test/file"),
            ("mp", "https://api.materialsproject.org/file"),
            ("icsd", "https://fixture.test/file"),
        ]
        with (
            patch.object(suppliers, "mp_api_key", return_value="dummy"),
            patch.dict(
                os.environ, {"ICSD_API_URL": "https://licensed.test/api", "ICSD_API_TOKEN": "dummy"}
            ),
            patch.object(requests, "Session") as session,
        ):
            for source, url in cases:
                with self.subTest(source=source, url=url), self.assertRaises(ValueError):
                    suppliers.remote(source, url=url)
            session.assert_not_called()

    def test_mp_and_icsd_credentials_stay_on_their_configured_hosts(self):
        observed = []

        def send(adapter, prepared, **options):
            observed.append(prepared)
            return response()

        with (
            patch.object(suppliers, "mp_api_key", return_value="dummy-mp"),
            patch.dict(
                os.environ,
                {"ICSD_API_URL": "https://licensed.test/api", "ICSD_API_TOKEN": "dummy-icsd"},
            ),
            patch.object(requests.adapters.HTTPAdapter, "send", send),
        ):
            suppliers.remote("mp")
            suppliers.remote("icsd")
            suppliers.remote("nist")
        self.assertEqual(observed[0].headers["X-API-KEY"], "dummy-mp")
        self.assertEqual(observed[1].headers["Authorization"], "Bearer dummy-icsd")
        self.assertNotIn("X-API-KEY", observed[1].headers)
        self.assertNotIn("Authorization", observed[2].headers)
        self.assertNotIn("X-API-KEY", observed[2].headers)

    def test_missing_icsd_access_is_pending_without_network(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(requests, "Session") as session:
            with self.assertRaises(suppliers.Pending):
                suppliers.remote("icsd")
            with patch.dict(os.environ, {"ICSD_API_URL": "https://licensed.test/api"}):
                with self.assertRaises(suppliers.Pending):
                    suppliers.remote("icsd")
            session.assert_not_called()

    def test_openkim_uses_post_form_and_selected_limit(self):
        observed = []

        def send(adapter, prepared, **options):
            observed.append(prepared)
            return response()

        with patch.object(requests.adapters.HTTPAdapter, "send", send):
            suppliers.remote("kim", params={"limit": "2"})
        self.assertEqual(observed[0].method, "POST")
        self.assertEqual(parse_qs(observed[0].body)["limit"], ["2"])
        self.assertEqual(parse_qs(observed[0].body)["database"], ["obj"])


class SourceFormatTests(unittest.TestCase):
    def test_each_catalog_format_accepts_a_small_representative_fixture(self):
        samples = {
            "mp": {"data": [{"material_id": "fixture", "formula_pretty": "Si"}]},
            "aflow": {"fixture": {"compound": "Si"}},
            "nomad": {"data": [{"entry_id": "fixture"}]},
            "materials-cloud": {"hits": {"hits": [{"id": "fixture"}]}},
            "published": {"data": {"id": "fixture"}},
            "kim": [{"kimcode": "fixture"}],
            "icsd": [{"id": "fixture"}],
        }
        for source, data in samples.items():
            with self.subTest(source=source):
                suppliers.validate(source, json.dumps(data).encode(), "application/json")
        for source, payload in {
            "mptrj": b"MPtrj",
            "nist": b"Interatomic Potential",
            "nep": b"NEP models",
            "cp2k-data": b"DZVP",
        }.items():
            with self.subTest(source=source):
                suppliers.validate(source, payload, "text/plain")

        from ase.io import read, write

        atoms = read(Path(__file__).resolve().parents[1] / "fixtures/structure.extxyz")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "fixture.cif"
            write(path, atoms)
            suppliers.validate("cod", path.read_bytes(), "chemical/x-cif")

    def test_login_empty_and_error_payloads_are_rejected(self):
        samples = {
            "mp": b'{"data":[]}',
            "nomad": b'{"data":[]}',
            "materials-cloud": b'{"hits":{"hits":[]}}',
            "published": b'{"data":{}}',
            "icsd": b'{"error":"login"}',
            "aflow": b"{}",
            "kim": b"[]",
        }
        for source, payload in samples.items():
            with self.subTest(source=source), self.assertRaises(ValueError):
                suppliers.validate(source, payload, "application/json")
        for source in ("mptrj", "nist", "nep", "cp2k-data"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                suppliers.validate(source, b"<html>login</html>", "text/html")
        for source, marker in (("nep", b"NEP"), ("cp2k-data", b"DZVP")):
            with self.subTest(source=source), self.assertRaises(ValueError):
                suppliers.validate(source, marker, "text/html")

    def test_local_files_enforce_size_and_reject_directories(self):
        with (
            tempfile.TemporaryDirectory() as temporary,
            patch.dict(os.environ, {"MATERIALS_UPLOAD_DIR": temporary}),
            patch.object(suppliers, "MAX_BYTES", 8),
        ):
            root = Path(temporary)
            (root / "large").write_bytes(b"x" * 9)
            (root / "directory").mkdir()
            for name in ("large", "directory"):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    suppliers.local_file("uploads", name)
            self.assertLessEqual(len(suppliers.list_local("uploads", limit=1)), 1)

    def test_missing_folder_configuration_and_non_directory_are_reported(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(suppliers.Pending):
                suppliers.folder("group")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "file"
            path.write_text("fixture")
            with (
                patch.dict(os.environ, {"GROUP_CALCULATIONS_DIR": str(path)}),
                self.assertRaises(ValueError),
            ):
                suppliers.folder("group")
