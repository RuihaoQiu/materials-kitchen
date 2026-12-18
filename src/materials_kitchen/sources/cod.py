"""Crystallography Open Database: public CIF files."""

from io import BytesIO

from materials_kitchen.sources.base import HttpSource
from materials_kitchen.sources.http import Sample


class Cod(HttpSource):
    def validate(self, sample: Sample) -> None:
        from ase.io import read

        if len(read(BytesIO(sample.payload), format="cif")) == 0:
            raise ValueError("CIF had no atoms")
