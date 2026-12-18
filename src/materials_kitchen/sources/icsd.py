"""ICSD: licensed, tenant-specific bearer-token endpoint."""

from typing import Any

from materials_kitchen import config
from materials_kitchen.sources.base import JsonSource, Pending


class Icsd(JsonSource):
    accepts_url = False

    def endpoint(self) -> str:
        url = config.setting("ICSD_API_URL")
        if not url:
            raise Pending("configure licensed ICSD_API_URL and provider authentication")
        return url

    def auth_headers(self) -> dict[str, str]:
        self.endpoint()
        token = config.setting("ICSD_API_TOKEN")
        if not token:
            raise Pending("configure ICSD_API_TOKEN for the licensed bearer endpoint")
        return {"Authorization": f"Bearer {token}"}

    def check_records(self, data: Any) -> None:
        if not isinstance(data, (dict, list)):
            raise ValueError("licensed API did not return JSON records")
