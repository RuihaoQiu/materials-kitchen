"""Read the structure the chef names, from a file or a saved source bundle, with its origin.

MK only reads what is there: a bundle's structure is taken exactly as the source returned it.
Choosing a cell, a setting or a record is the chef's job.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from materials_kitchen import storage
from materials_kitchen.sources.mp import material_key

ARTIFACT = "artifact"
# Saved Materials Project responses hold records under "data", each with a pymatgen structure.
MP_SOURCE = "mp"
MP_RECORDS = "data"
MP_ID = "material_id"


@dataclass
class LoadedStructure:
    atoms: Any
    origin: dict[str, Any]
    files: list[Path]


def load(
    path: Path,
    *,
    record: str | None = None,
    format_name: str | None = None,
    derived_from: Path | None = None,
) -> LoadedStructure:
    """Read a structure file, or the structure inside a saved bundle when given its folder."""
    if path.is_dir():
        if derived_from:
            raise ValueError("a saved bundle is its own source; drop --derived-from")
        return _from_bundle(path, record, format_name)
    if record:
        raise ValueError("--record picks a record from a saved bundle; give the bundle's folder")
    origin = {"filename": path.name, "sha256": _sha256(path)}
    files = [path]
    if derived_from:
        origin["derived_from"] = bundle_link(storage.verified_bundle(derived_from))
        artifact = derived_from / ARTIFACT
        if artifact.resolve() != path.resolve():
            files.append(artifact)
    return LoadedStructure(_read_file(path, format_name), origin, files)


def bundle_link(provenance: dict[str, Any]) -> dict[str, str]:
    return {key: provenance[key] for key in ("source", "identifier", "sha256")}


def derivation(bundles: list[Path], records: list[str]) -> list[dict[str, Any]]:
    """Link files the chef wrote to the saved bundles, and named MP records, they came from.

    Each bundle is checked against its provenance and each record against the bundles holding
    it; the files themselves are not read, so the link is the chef's claim, checked for sources.
    """
    if records and not bundles:
        raise ValueError("--record names records of the bundles given with --derived-from")
    links = [_derivation_link(bundle, records) for bundle in bundles]
    mp_links = [link for link in links if "records" in link]
    if records and not mp_links:
        raise ValueError("--record applies to Materials Project bundles only")
    found = {material_key(held) for link in mp_links for held in link["records"]}
    missing = [record for record in records if material_key(record) not in found]
    if missing:
        raise ValueError(f"no bundle given with --derived-from holds {', '.join(missing)}")
    for bundle, link in zip(bundles, links, strict=True):
        if link.get("records") == []:
            raise ValueError(f"{bundle} holds none of the records named; drop it or name its own")
    return links


def _derivation_link(bundle: Path, records: list[str]) -> dict[str, Any]:
    provenance = storage.verified_bundle(bundle)
    link: dict[str, Any] = bundle_link(provenance)
    if records and provenance["source"] == MP_SOURCE:
        wanted = {material_key(record) for record in records}
        held = [str(record.get(MP_ID)) for record in _mp_records(bundle / ARTIFACT)]
        link["records"] = [material for material in held if material_key(material) in wanted]
    return link


def _from_bundle(bundle: Path, record: str | None, format_name: str | None) -> LoadedStructure:
    provenance = storage.verified_bundle(bundle)
    artifact = bundle / ARTIFACT
    origin = {"filename": ARTIFACT, "sha256": provenance["sha256"]}
    origin["derived_from"] = bundle_link(provenance)
    if provenance["source"] == MP_SOURCE:
        atoms, origin["record"] = _mp_structure(artifact, record)
    elif record:
        raise ValueError("--record applies to Materials Project bundles only")
    else:
        format_name = format_name or _format_from_name(provenance["identifier"])
        if not format_name:
            raise ValueError("give --format (an ASE format name such as cif) to read this bundle")
        atoms = _read_file(artifact, format_name)
    return LoadedStructure(atoms, origin, [artifact])


def _mp_structure(artifact: Path, wanted: str | None) -> tuple[Any, str]:
    from pymatgen.core import Structure
    from pymatgen.io.ase import AseAtomsAdaptor

    chosen = _choose_record(_mp_records(artifact), wanted)
    if "structure" not in chosen:
        raise ValueError(f"{chosen[MP_ID]} has no structure; query MP with structure in _fields")
    structure = Structure.from_dict(chosen["structure"])
    return AseAtomsAdaptor.get_atoms(structure), chosen[MP_ID]


def _mp_records(artifact: Path) -> list[dict[str, Any]]:
    return json.loads(artifact.read_text(encoding="utf-8")).get(MP_RECORDS) or []


def _choose_record(records: list[dict[str, Any]], wanted: str | None) -> dict[str, Any]:
    held = [record.get(MP_ID) for record in records]
    if wanted is None and len(records) == 1:
        return records[0]
    if wanted is None:
        raise ValueError(f"the bundle holds {', '.join(map(str, held))}; pick one with --record")
    for record in records:
        if material_key(str(record.get(MP_ID))) == material_key(wanted):
            return record
    raise ValueError(f"the bundle has no record {wanted}; it holds {', '.join(map(str, held))}")


def _format_from_name(identifier: str) -> str | None:
    """The ASE format a saved file's original name shows (si.cif, POSCAR), if it shows one."""
    from ase.io.formats import UnknownFileTypeError, filetype

    try:
        return filetype(identifier, read=False)
    except UnknownFileTypeError:
        return None


def _read_file(path: Path, format_name: str | None) -> Any:
    from ase.io import read

    return read(path, format=format_name)


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
