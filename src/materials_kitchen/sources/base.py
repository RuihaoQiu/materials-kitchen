"""Base classes for catalog sources: bounded remote HTTP sources and configured local folders.

A source module overrides only what is particular to that provider (credentials, extra hosts,
request shape, response validation); everything else is shared here.
"""

import hashlib
import json
from itertools import islice
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from materials_kitchen import config
from materials_kitchen.sources.http import (
    DEFAULT_HEADERS,
    SAMPLE_LIMIT_BYTES,
    HttpRequest,
    Sample,
    fetch,
    require_https,
)

LISTING_LIMIT = 10
# Only these exception types carry messages we wrote; others report their type name alone.
DETAILED_FAILURES = (ValueError, FileNotFoundError, PermissionError)
PROBE_FAILURES = (ValueError, OSError, KeyError, IndexError, TypeError)


class Pending(Exception):
    """Access or configuration required before a check can run."""


class Source:
    def __init__(self, entry: dict[str, Any]) -> None:
        self.entry = entry
        self.id: str = entry["id"]

    def probe(self) -> dict[str, Any]:
        """Run the bounded readiness check, reporting failures as data rather than raising."""
        try:
            return self.check_access()
        except Pending as exc:
            return {"status": "pending", "evidence": str(exc)}
        except PROBE_FAILURES as exc:
            detail = str(exc) if type(exc) in DETAILED_FAILURES else type(exc).__name__
            return {"status": "failed", "evidence": detail}

    def check_access(self) -> dict[str, Any]:
        raise NotImplementedError

    def provenance_details(self, payload: bytes, params: dict[str, str]) -> dict[str, Any]:
        """Facts about a saved response worth keeping next to it; most sources have none."""
        return {}


class HttpSource(Source):
    extra_hosts: frozenset[str] = frozenset()
    accepts_url = True

    def fetch(self, *, url: str | None = None, params: dict[str, str] | None = None) -> Sample:
        return fetch(self.build_request(url, params))

    def build_request(self, url: str | None, params: dict[str, str] | None) -> HttpRequest:
        headers = DEFAULT_HEADERS | self.auth_headers()
        if url and not self.accepts_url:
            raise ValueError(
                "credentialed connectors use the configured endpoint and query parameters"
            )
        endpoint = url or self.endpoint()
        parsed = require_https(endpoint)
        if url and parsed.hostname not in self.allowed_hosts():
            raise ValueError("URL host is outside this source's configured origins")
        if not params:
            return HttpRequest("GET", endpoint, headers)
        defaults = self.query_defaults(
            dict(parse_qsl(parsed.query, keep_blank_values=True)), params
        )
        return HttpRequest(
            "GET", urlunsplit(parsed._replace(query="")), headers, params=defaults | params
        )

    def endpoint(self) -> str:
        return self.entry["probe"]

    def auth_headers(self) -> dict[str, str]:
        return {}

    def allowed_hosts(self) -> set[str]:
        return {urlsplit(self.entry["probe"]).hostname, *self.extra_hosts}

    def query_defaults(self, defaults: dict[str, str], params: dict[str, str]) -> dict[str, str]:
        """Adjust the probe URL's query before caller parameters are applied."""
        return defaults

    def validate(self, sample: Sample) -> None:
        """Reject empty responses and common login/error pages."""
        raise NotImplementedError

    def check_access(self) -> dict[str, Any]:
        sample = self.fetch()
        self.validate(sample)
        return {
            "status": "verified sample",
            "evidence": f"{sample.host}, {len(sample.payload)} bytes",
            "sha256": hashlib.sha256(sample.payload).hexdigest(),
        }


class JsonSource(HttpSource):
    records_key: str | None = None

    def records(self, document: Any) -> Any:
        return document[self.records_key] if self.records_key else document

    def validate(self, sample: Sample) -> None:
        data = self.records(json.loads(sample.payload))
        if not data or isinstance(data, dict) and {"error", "errors"} & data.keys():
            raise ValueError("API returned no representative records or returned an error")
        self.check_records(data)

    def check_records(self, data: Any) -> None:
        """Source-specific schema checks on non-empty records."""


class MarkerSource(HttpSource):
    marker: bytes
    rejects_html = False

    def validate(self, sample: Sample) -> None:
        if self.marker not in sample.payload.lower() or (
            self.rejects_html and "html" in sample.content_type
        ):
            raise ValueError("response did not contain the expected source content")


class FolderSource(Source):
    discloses_names = True

    def directory(self) -> Path:
        setting = self.entry["setting"]
        location = config.setting(setting) or self.default_location()
        if not location:
            raise Pending(f"configure {setting}")
        path = Path(location).expanduser().resolve(strict=True)
        if not path.is_dir():
            raise ValueError("configured path is not a directory")
        return path

    def default_location(self) -> str | None:
        return None

    def list_names(self) -> list[str]:
        return [path.name for path in islice(self.directory().iterdir(), LISTING_LIMIT)]

    def read_file(self, name: str) -> bytes:
        root = self.directory()
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError("select a regular file inside the configured directory")
        with path.open("rb") as stream:
            payload = stream.read(SAMPLE_LIMIT_BYTES + 1)
        if len(payload) > SAMPLE_LIMIT_BYTES:
            raise ValueError("file exceeds bounded sample size")
        return payload

    def check_access(self) -> dict[str, Any]:
        entries = self.list_names()
        return {
            "status": "verified directory",
            "evidence": f"listed {len(entries)} entries (capped at {LISTING_LIMIT})",
        }
