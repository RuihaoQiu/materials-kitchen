"""OpenKIM: the query API takes an HTML form POST rather than query parameters."""

from materials_kitchen.sources.base import JsonSource
from materials_kitchen.sources.http import DEFAULT_HEADERS, HttpRequest

PROBE_FORM = {
    "query": '{"type":"mo"}',
    "fields": '{"kimcode":1}',
    "limit": "1",
    "database": "obj",
}


class OpenKim(JsonSource):
    def build_request(self, url: str | None, params: dict[str, str] | None) -> HttpRequest:
        if url is not None:
            return super().build_request(url, params)
        return HttpRequest(
            "POST", self.endpoint(), DEFAULT_HEADERS, data=PROBE_FORM | (params or {})
        )
