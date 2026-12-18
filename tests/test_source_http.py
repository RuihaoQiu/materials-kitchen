"""The shared bounded fetcher: streaming, size cap, no redirects, sanitized errors."""

from unittest.mock import patch

import pytest
import requests
from fakes import fake_response

from materials_kitchen import sources
from materials_kitchen.sources.http import SAMPLE_LIMIT_BYTES

SECRET = "secret-fixture"
NIST = sources.get("nist")


def test_get_is_streamed_with_timeouts_and_reports_host() -> None:
    observed = []

    def send(adapter, prepared, **options):
        observed.append((prepared.method, options["timeout"], options["stream"]))
        return fake_response(b"fixture")

    with patch.object(requests.adapters.HTTPAdapter, "send", send):
        sample = NIST.fetch()
    assert observed == [("GET", (8, 12), True)]
    assert sample == sources.Sample(b"fixture", "text/plain", "www.ctcms.nist.gov")


@pytest.mark.parametrize("status", [301, 302, 401, 403, 429, 500])
def test_non_ok_status_fails_once_without_following_or_echoing(status: int) -> None:
    with patch.object(
        requests.adapters.HTTPAdapter, "send", return_value=fake_response(SECRET.encode(), status)
    ) as send:
        with pytest.raises(ValueError, match=str(status)) as error:
            NIST.fetch()
    assert SECRET not in str(error.value)
    assert send.call_count == 1


def test_oversized_response_fails_closed() -> None:
    oversized = fake_response(b"x" * (SAMPLE_LIMIT_BYTES + 1))
    with (
        patch.object(requests.adapters.HTTPAdapter, "send", return_value=oversized),
        pytest.raises(ValueError, match="bounded"),
    ):
        NIST.fetch()


def test_broken_stream_error_is_sanitized() -> None:
    broken = fake_response()
    broken.iter_content = lambda size: (_ for _ in ()).throw(
        requests.exceptions.ChunkedEncodingError(SECRET)
    )
    with patch.object(requests.adapters.HTTPAdapter, "send", return_value=broken):
        with pytest.raises(ValueError, match="stream failed") as error:
            NIST.fetch()
    assert SECRET not in str(error.value)


@pytest.mark.parametrize(
    "failure",
    [
        requests.exceptions.ProxyError(f"403 denied {SECRET}"),
        requests.exceptions.ProxyError(SECRET),
        requests.exceptions.SSLError(SECRET),
        requests.exceptions.Timeout(SECRET),
    ],
)
def test_transport_errors_are_sanitized(failure: Exception) -> None:
    with patch.object(requests.adapters.HTTPAdapter, "send", side_effect=failure):
        with pytest.raises(ValueError) as error:
            NIST.fetch()
    assert SECRET not in str(error.value)
