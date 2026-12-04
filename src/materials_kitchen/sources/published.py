"""Published datasets: DataCite DOI metadata."""

from materials_kitchen.sources.base import JsonSource


class Published(JsonSource):
    records_key = "data"
