"""NOMAD: calculation archive entry metadata."""

from materials_kitchen.sources.base import JsonSource


class Nomad(JsonSource):
    records_key = "data"
