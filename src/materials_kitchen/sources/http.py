"""The one bounded HTTPS fetcher every remote source uses.

Redirects are never followed (requests would buffer redirect bodies and could carry credentials to
another host), responses are capped at SAMPLE_LIMIT_BYTES while streaming, and errors name only
the host, never headers or credentials.
"""

from dataclasses import dataclass
from urllib.parse import SplitResult, urlsplit

import requests

SAMPLE_LIMIT_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 16384
TIMEOUT_SECONDS = (8, 12)
DEFAULT_HEADERS = {"User-Agent": "materials-kitchen/0.1", "Accept": "*/*"}
HTTP_OK = 200


@dataclass(frozen=True)
class HttpRequest:
    method: str
    url: str
    headers: dict[str, str]
    params: dict[str, str] | None = None
    data: dict[str, str] | None = None


@dataclass(frozen=True)
class Sample:
    payload: bytes
    content_type: str
    host: str


def require_https(url: str) -> SplitResult:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("source URL must use HTTPS without embedded credentials")
    return parsed


def fetch(request: HttpRequest) -> Sample:
    host = require_https(request.url).hostname
    with requests.Session() as session:
        prepared = session.prepare_request(
            requests.Request(
                request.method,
                request.url,
                params=request.params,
                headers=request.headers,
                data=request.data,
            )
        )
        settings = session.merge_environment_settings(prepared.url, {}, True, None, None)
        adapter = session.get_adapter(prepared.url)
        try:
            response = adapter.send(prepared, timeout=TIMEOUT_SECONDS, **settings)
        except requests.exceptions.ProxyError as exc:
            if "403" in str(exc) or "denied" in str(exc).lower():
                raise ValueError(f"proxy denied {host}") from None
            raise ValueError(f"proxy connection failed for {host}") from None
        except requests.exceptions.RequestException as exc:
            raise ValueError(f"{type(exc).__name__} for {host}") from None
        with response:
            if response.status_code != HTTP_OK:
                raise ValueError(f"{host} returned HTTP {response.status_code}")
            payload = _read_bounded(response, host)
            return Sample(payload, response.headers.get("Content-Type", ""), host)


def _read_bounded(response: requests.Response, host: str) -> bytes:
    chunks = bytearray()
    try:
        for chunk in response.iter_content(CHUNK_BYTES):
            chunks.extend(chunk)
            if len(chunks) > SAMPLE_LIMIT_BYTES:
                raise ValueError("response exceeds bounded sample size")
    except requests.exceptions.RequestException:
        raise ValueError(f"response stream failed for {host}") from None
    return bytes(chunks)
