"""Materials Cloud: archive record search."""

from typing import Any

from materials_kitchen.sources.base import JsonSource


class MaterialsCloud(JsonSource):
    def records(self, document: Any) -> Any:
        return document["hits"]["hits"]
