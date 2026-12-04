"""Materials Project: authenticated summary API."""

from typing import Any

from materials_kitchen import config
from materials_kitchen.sources.base import JsonSource, Pending

SEARCH_FILTERS = {"formula", "chemsys", "elements"}


def api_key() -> str | None:
    """Read MP_API_KEY from the environment or local .env; its value never enters errors."""
    key = config.setting("MP_API_KEY")
    # A key with whitespace would be echoed by requests' invalid-header error.
    if key and any(character.isspace() for character in key):
        raise ValueError("MP_API_KEY must not contain whitespace")
    return key


class MaterialsProject(JsonSource):
    records_key = "data"
    accepts_url = False

    def auth_headers(self) -> dict[str, str]:
        key = api_key()
        if not key:
            raise Pending("configure MP_API_KEY in environment settings or the local .env")
        return {"X-API-KEY": key}

    def query_defaults(self, defaults: dict[str, str], params: dict[str, str]) -> dict[str, str]:
        # A real material search must not inherit the mp-149 readiness probe.
        if "material_ids" not in params and SEARCH_FILTERS & params.keys():
            defaults.pop("material_ids", None)
        return defaults

    def check_records(self, data: Any) -> None:
        # Check the response schema only; preserve returned IDs rather than asserting a mapping.
        if not isinstance(data, list) or not all(_is_summary(record) for record in data):
            raise ValueError("invalid Materials Project metadata records")


def _is_summary(record: Any) -> bool:
    return isinstance(record, dict) and all(
        isinstance(record.get(field), str) and record[field]
        for field in ("material_id", "formula_pretty")
    )
