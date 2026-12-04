"""The source catalog: one Source object per catalog entry, keyed by source ID."""

import json

from materials_kitchen.paths import DATA_DIR
from materials_kitchen.sources.aflow import Aflow
from materials_kitchen.sources.base import FolderSource, HttpSource, Pending, Source
from materials_kitchen.sources.cod import Cod
from materials_kitchen.sources.cp2k_data import Cp2kData
from materials_kitchen.sources.folders import Uploads, VaspPotcar
from materials_kitchen.sources.http import Sample
from materials_kitchen.sources.icsd import Icsd
from materials_kitchen.sources.kim import OpenKim
from materials_kitchen.sources.materials_cloud import MaterialsCloud
from materials_kitchen.sources.mp import MaterialsProject
from materials_kitchen.sources.mptrj import Mptrj
from materials_kitchen.sources.nep import Nep
from materials_kitchen.sources.nist import Nist
from materials_kitchen.sources.nomad import Nomad
from materials_kitchen.sources.published import Published

__all__ = ["CATALOG", "FolderSource", "HttpSource", "Pending", "Sample", "Source", "get"]

SOURCE_TYPES: dict[str, type[Source]] = {
    "mp": MaterialsProject,
    "icsd": Icsd,
    "cod": Cod,
    "aflow": Aflow,
    "nomad": Nomad,
    "materials-cloud": MaterialsCloud,
    "mptrj": Mptrj,
    "published": Published,
    "kim": OpenKim,
    "nist": Nist,
    "nep": Nep,
    "vasp-potcar": VaspPotcar,
    "cp2k-data": Cp2kData,
    "group": FolderSource,
    "local-reference": FolderSource,
    "uploads": Uploads,
}

CATALOG: dict[str, dict] = {
    entry["id"]: entry
    for entry in json.loads((DATA_DIR / "sources.json").read_text(encoding="utf-8"))
}
SOURCES: dict[str, Source] = {
    source_id: SOURCE_TYPES[source_id](entry) for source_id, entry in CATALOG.items()
}


def get(source_id: str) -> Source:
    return SOURCES[source_id]
