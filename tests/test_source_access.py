"""Credential scoping, approved origins and per-source request shapes."""

import os
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from fakes import fake_response

from materials_kitchen import sources

ICSD_SETTINGS = {"ICSD_API_URL": "https://licensed.test/api", "ICSD_API_TOKEN": "dummy-icsd"}
MP_RECORDS = b'{"data":[{"material_id":"fixture","formula_pretty":"SiO2"}]}'


def capture_requests(payload: bytes = b"fixture"):
    observed = []

    def send(adapter, prepared, **options):
        observed.append(prepared)
        return fake_response(payload)

    return observed, patch.object(requests.adapters.HTTPAdapter, "send", send)


@pytest.mark.parametrize(
    ("source_id", "url"),
    [
        ("nist", "http://www.ctcms.nist.gov/file"),
        ("nist", "https://user:secret@www.ctcms.nist.gov/file"),
        ("nist", "https://evil.test/file"),
        ("mp", "https://api.materialsproject.org/file"),
        ("icsd", "https://fixture.test/file"),
    ],
)
def test_unapproved_urls_never_open_a_session(
    isolated_settings: Path, source_id: str, url: str
) -> None:
    os.environ.update({"MP_API_KEY": "dummy-mp", **ICSD_SETTINGS})
    with patch.object(requests, "Session") as session:
        with pytest.raises(ValueError):
            sources.get(source_id).fetch(url=url)
    session.assert_not_called()


@pytest.mark.parametrize(
    ("source_id", "url"),
    [
        ("aflow", "https://aflowlib.org/prototype"),
        ("mptrj", "https://ndownloader.figshare.com/files/1"),
        ("nep", "https://raw.githubusercontent.com/repo/file"),
    ],
)
def test_listed_alternate_hosts_are_accepted(source_id: str, url: str) -> None:
    observed, send = capture_requests()
    with send:
        sources.get(source_id).fetch(url=url)
    assert urlsplit(observed[0].url).hostname == urlsplit(url).hostname


def test_credentials_are_sent_only_to_their_own_source(isolated_settings: Path) -> None:
    os.environ.update({"MP_API_KEY": "dummy-mp", **ICSD_SETTINGS})
    observed, send = capture_requests()
    with send:
        for source_id in ("mp", "icsd", "nist"):
            sources.get(source_id).fetch()
    mp, icsd, nist = (request.headers for request in observed)
    assert mp["X-API-KEY"] == "dummy-mp"
    assert icsd["Authorization"] == "Bearer dummy-icsd" and "X-API-KEY" not in icsd
    assert "Authorization" not in nist and "X-API-KEY" not in nist


@pytest.mark.parametrize("settings", [{}, {"ICSD_API_URL": "https://licensed.test/api"}])
def test_incomplete_icsd_access_is_pending_without_network(
    isolated_settings: Path, settings: dict[str, str]
) -> None:
    os.environ.update(settings)
    with patch.object(requests, "Session") as session:
        with pytest.raises(sources.Pending):
            sources.get("icsd").fetch()
    session.assert_not_called()


def test_openkim_posts_a_form_with_the_selected_limit() -> None:
    observed, send = capture_requests()
    with send:
        sources.get("kim").fetch(params={"limit": "2"})
    form = parse_qs(observed[0].body)
    assert (observed[0].method, form["limit"], form["database"]) == ("POST", ["2"], ["obj"])


@pytest.mark.parametrize(
    ("params", "expected_ids"),
    [
        ({"formula": "SiO2"}, None),
        ({"chemsys": "O-Si"}, None),
        ({"elements": "Si,O"}, None),
        ({"material_ids": "fixture"}, ["fixture"]),
        (None, ["mp-149"]),
    ],
)
def test_mp_searches_do_not_inherit_the_probe_material_id(
    isolated_settings: Path, params: dict[str, str] | None, expected_ids: list[str] | None
) -> None:
    os.environ["MP_API_KEY"] = "dummy-mp"
    observed, send = capture_requests(MP_RECORDS)
    with send:
        sources.get("mp").fetch(params=params)
    assert parse_qs(urlsplit(observed[0].url).query).get("material_ids") == expected_ids


def test_environment_key_precedes_local_file(isolated_settings: Path) -> None:
    (isolated_settings / ".env").write_text("MP_API_KEY=file-fixture\n")
    os.environ["MP_API_KEY"] = "environment-fixture"
    observed, send = capture_requests(MP_RECORDS)
    with send:
        sources.get("mp").fetch()
    assert observed[0].headers["X-API-KEY"] == "environment-fixture"


@pytest.mark.parametrize("value", ['"fixture-key" # comment', "'fixture-key'", "fixture-key # c"])
def test_local_key_quotes_and_comments_never_enter_environment(
    isolated_settings: Path, value: str
) -> None:
    (isolated_settings / ".env").write_text(f"MP_API_KEY={value}\n")
    observed, send = capture_requests(MP_RECORDS)
    with send:
        sources.get("mp").fetch()
    assert observed[0].headers["X-API-KEY"] == "fixture-key"
    assert "MP_API_KEY" not in os.environ


def test_empty_key_is_pending_without_a_session(isolated_settings: Path) -> None:
    (isolated_settings / ".env").write_text("MP_API_KEY=\n")
    with patch.object(requests, "Session") as session:
        with pytest.raises(sources.Pending):
            sources.get("mp").fetch()
    session.assert_not_called()


@pytest.mark.parametrize(
    "line", ['MP_API_KEY="sensitive-fixture\n', 'MP_API_KEY="sensitive fixture"\n']
)
def test_malformed_key_error_never_contains_the_key(isolated_settings: Path, line: str) -> None:
    (isolated_settings / ".env").write_text(line)
    with pytest.raises(ValueError) as error:
        sources.get("mp").fetch()
    assert "sensitive" not in str(error.value)
