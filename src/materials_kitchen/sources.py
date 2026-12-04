"""Bounded, read-only access to the source catalog."""

import json
import os
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit, urlunsplit

import requests

from materials_kitchen.paths import DATA_DIR, PROJECT_ROOT

CATALOG = {item["id"]: item for item in json.loads((DATA_DIR / "sources.json").read_text())}
MAX_BYTES = 2 * 1024 * 1024


class Pending(Exception):
    """Access or configuration required before a check can run."""


def mp_api_key():
    """Read MP_API_KEY from the environment, then this checkout's local .env.

    Supports KEY=value and single/double quoted values; no interpolation.
    The file is read on demand and its contents never enter error messages.
    """
    configured = os.environ.get("MP_API_KEY")
    if configured:
        return configured
    path = PROJECT_ROOT / ".env"
    if not path.is_file():
        return None
    import re

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.strip().partition("=")
        if not separator or name.strip() != "MP_API_KEY":
            continue
        value = value.strip()
        if not value or value.startswith("#"):
            return None
        if value[0] in (chr(34), chr(39)):
            match = re.fullmatch(r"([\"'])(.*?)\1\s*(?:#.*)?", value)
            if not match:
                raise ValueError("Invalid quoted MP_API_KEY in local .env")
            value = match.group(2)
        else:
            value = value.split(" #", 1)[0].rstrip()
        if any(character.isspace() for character in value):
            raise ValueError("MP_API_KEY in local .env must not contain whitespace")
        return value or None
    return None


def folder(source):
    setting = CATALOG[source]["setting"]
    location = os.environ.get(setting)
    if not location and source == "uploads":
        location = (
            str(
                Path(os.environ.get("MATERIALS_STORAGE_ROOT", PROJECT_ROOT / ".kitchen"))
                / "uploads"
            )
            if os.name == "nt"
            else "/workspace/shared/downloads"
        )
    if not location:
        raise Pending(f"configure {setting}")
    path = Path(location).expanduser().resolve(strict=True)
    if not path.is_dir():
        raise ValueError("configured path is not a directory")
    return path


def list_local(source, limit=10):
    from itertools import islice

    return [path.name for path in islice(folder(source).iterdir(), limit)]


def local_file(source, name):
    root = folder(source)
    path = (root / name).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("select a regular file inside the configured directory")
    with path.open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("file exceeds bounded sample size")
    return payload


def remote(source, *, url=None, params=None):
    item = CATALOG[source]
    if item["kind"] == "folder":
        raise ValueError("this source uses a configured directory")
    endpoint = item["probe"]
    headers = {"User-Agent": "materials-kitchen/0.1", "Accept": "*/*"}
    data = None
    if source == "mp":
        token = mp_api_key()
        if not token:
            raise Pending("configure MP_API_KEY in environment settings or the local .env")
        headers["X-API-KEY"] = token
    if source == "icsd":
        endpoint = os.environ.get("ICSD_API_URL")
        token = os.environ.get("ICSD_API_TOKEN")
        if not endpoint:
            raise Pending("configure licensed ICSD_API_URL and provider authentication")
        if not token:
            raise Pending("configure ICSD_API_TOKEN for the licensed bearer endpoint")
        headers["Authorization"] = f"Bearer {token}"
    if source == "kim" and url is None:
        data = {
            "query": '{"type":"mo"}',
            "fields": '{"kimcode":1}',
            "limit": "1",
            "database": "obj",
        }
        if params:
            data.update(params)
            params = None
    if url and source in {"mp", "icsd"}:
        raise ValueError("credentialed connectors use the configured endpoint and query parameters")
    endpoint = url or endpoint
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("source URL must use HTTPS without embedded credentials")
    if url:
        origin = urlsplit(item["probe"]).hostname
        alternate_hosts = {
            "aflow": {"aflowlib.org", "www.aflowlib.org"},
            "mptrj": {"api.figshare.com", "figshare.com", "ndownloader.figshare.com"},
        }
        if parsed.hostname not in {origin, *alternate_hosts.get(source, set())}:
            raise ValueError("URL host is outside this source's configured origins")
    if params:
        defaults = dict(parse_qsl(parsed.query, keep_blank_values=True))
        # A real material search must not inherit the mp-149 readiness probe.
        if (
            source == "mp"
            and "material_ids" not in params
            and {"formula", "chemsys", "elements"}.intersection(params)
        ):
            defaults.pop("material_ids", None)
        params = defaults | params
        endpoint = urlunsplit(parsed._replace(query=""))
    # Requests follows redirects internally and can buffer redirect bodies. Handle
    # redirects as explicit configuration so response size and credentials stay scoped.
    with requests.Session() as session:
        request = requests.Request(
            "POST" if data else "GET", endpoint, params=params, headers=headers, data=data
        )
        prepared = session.prepare_request(request)
        settings = session.merge_environment_settings(prepared.url, {}, True, None, None)
        adapter = session.get_adapter(prepared.url)
        try:
            response = adapter.send(prepared, timeout=(8, 12), **settings)
        except requests.exceptions.ProxyError as exc:
            if "403" in str(exc) or "denied" in str(exc).lower():
                raise ValueError(f"proxy denied {parsed.hostname}") from None
            raise ValueError(f"proxy connection failed for {parsed.hostname}") from None
        except requests.exceptions.RequestException as exc:
            raise ValueError(f"{type(exc).__name__} for {parsed.hostname}") from None
        with response:
            if response.status_code != 200:
                raise ValueError(f"{parsed.hostname} returned HTTP {response.status_code}")
            chunks = bytearray()
            try:
                for chunk in response.iter_content(16384):
                    chunks.extend(chunk)
                    if len(chunks) > MAX_BYTES:
                        raise ValueError("response exceeds bounded sample size")
            except requests.exceptions.RequestException:
                raise ValueError(f"response stream failed for {parsed.hostname}") from None
            return bytes(chunks), response.headers.get("Content-Type", ""), parsed.hostname


def validate(source, payload, content_type):
    """Reject empty responses and common login/error pages."""
    if source in {"mp", "aflow", "nomad", "materials-cloud", "published", "kim", "icsd"}:
        document = json.loads(payload)
        key = {"mp": "data", "nomad": "data", "materials-cloud": "hits", "published": "data"}.get(
            source
        )
        data = document[key] if key else document
        if source == "materials-cloud":
            data = data["hits"]
        if not data or isinstance(data, dict) and {"error", "errors"} & data.keys():
            raise ValueError("API returned no representative records or returned an error")
        if source == "icsd" and not isinstance(data, (dict, list)):
            raise ValueError("licensed API did not return JSON records")
        if source == "mp":
            # Infrastructure validation checks the response schema. Preserve the
            # returned ID; do not assert an unverified mapping to a requested ID.
            if not isinstance(data, list) or not all(
                isinstance(record, dict)
                and isinstance(record.get("material_id"), str)
                and record["material_id"]
                and isinstance(record.get("formula_pretty"), str)
                and record["formula_pretty"]
                for record in data
            ):
                raise ValueError("invalid Materials Project metadata records")
    elif source == "cod":
        from io import BytesIO

        from ase.io import read

        if len(read(BytesIO(payload), format="cif")) == 0:
            raise ValueError("CIF had no atoms")
    else:
        marker = {
            "mptrj": b"mptrj",
            "nist": b"interatomic potential",
            "nep": b"nep",
            "cp2k-data": b"dzvp",
        }[source]
        if marker not in payload.lower() or (
            source in {"nep", "cp2k-data"} and "html" in content_type
        ):
            raise ValueError("response did not contain the expected source content")
