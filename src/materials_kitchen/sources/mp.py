"""Materials Project: authenticated summary API."""

import json
from typing import Any

from materials_kitchen import config
from materials_kitchen.sources.base import JsonSource, Pending

SEARCH_FILTERS = {"formula", "chemsys", "elements"}
ID_PARAMETER = "material_ids"
# MP's AlphaID writes the legacy number in base 26 with a = 0: mp-149 is also mp-aaaaaaft.
ALPHA_ID_BASE = 26


def legacy_id(material_id: str) -> str | None:
    """The legacy form of an MP material ID (mp-aaaaadtm is mp-2534), or None if it has none."""
    key = material_key(material_id)
    return f"{key[0]}-{key[1]}" if isinstance(key, tuple) else None


def material_key(material_id: str) -> tuple[str, int] | str:
    """Return one key for both forms of an MP material ID, legacy (mp-30) and AlphaID."""
    prefix, _, body = material_id.rpartition("-")
    if body.isdigit():
        return prefix, int(body)
    if body.isascii() and body.isalpha() and body.islower():
        value = 0
        for letter in body:
            value = value * ALPHA_ID_BASE + ord(letter) - ord("a")
        return prefix, value
    return material_id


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

    def provenance_details(self, payload: bytes, params: dict[str, str]) -> dict[str, Any]:
        """Record which materials came back, and any requested one that did not."""
        try:
            records = json.loads(payload).get("data") or []
        except (ValueError, AttributeError):
            return {}
        returned = [record.get("material_id") for record in records if isinstance(record, dict)]
        requested = [value for value in params.get(ID_PARAMETER, "").split(",") if value]
        returned_keys = {material_key(str(value)) for value in returned}
        missing = [value for value in requested if material_key(value) not in returned_keys]
        legacy = {str(value): legacy_id(str(value)) for value in returned}
        legacy = {value: old for value, old in legacy.items() if old and old != value}
        return (
            {"returned_ids": returned}
            | ({"legacy_ids": legacy} if legacy else {})
            | ({"requested_ids_not_returned": missing} if missing else {})
        )

    def check_records(self, data: Any) -> None:
        # Check the response schema only; preserve returned IDs rather than asserting a mapping.
        if not isinstance(data, list) or not all(_is_summary(record) for record in data):
            raise ValueError("invalid Materials Project metadata records")


def _is_summary(record: Any) -> bool:
    return isinstance(record, dict) and all(
        isinstance(record.get(field), str) and record[field]
        for field in ("material_id", "formula_pretty")
    )
