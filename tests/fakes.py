"""Small fakes shared by HTTP-facing tests."""

import requests


def fake_response(
    payload: bytes = b"fixture", status: int = 200, content_type: str = "text/plain"
) -> requests.Response:
    result = requests.Response()
    result.status_code = status
    result.headers["Content-Type"] = content_type
    result._content = payload
    result._content_consumed = True
    result.url = "https://fixture.test/metadata"
    return result
