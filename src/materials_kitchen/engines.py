"""Engine input scaffolds, output inspection and local engine inventory."""

import hashlib
import importlib.util
import json
import re
import shutil

from materials_kitchen import config
from materials_kitchen.paths import DATA_DIR

BACKENDS = json.loads((DATA_DIR / "backends.json").read_text(encoding="utf-8"))

INPUTS = {
    "vasp": (
        "POSCAR",
        "vasp",
        "INCAR.template",
        "# Select and document electronic settings.\n# Supply KPOINTS and authorized POTCAR separately.\n",
    ),
    "cp2k": (
        "coordinates.xyz",
        "xyz",
        "cp2k.inp.template",
        "&GLOBAL\n  PROJECT kitchen\n  RUN_TYPE <SELECT>\n&END GLOBAL\n# Add FORCE_EVAL, cell, coordinate reference and explicit KIND basis/potentials.\n",
    ),
    "lammps": (
        "structure.data",
        "lammps-data",
        "in.lammps.template",
        "# Select units and atom style before using read_data.\n# Add compatible pair_style, pair_coeff and protocol.\n",
    ),
    "gpumd": (
        "model.xyz",
        "extxyz",
        "run.in.template",
        "# Select a compatible NEP potential and verify species order.\n# Add an explicit simulation protocol only for a research task.\n",
    ),
}


# The structure alone, with no template: for a Python or ASE script (an ML potential run).
PLAIN_STRUCTURE = "structure"
PLAIN_STRUCTURE_FILE = ("structure.extxyz", "extxyz")
PREPARE_TARGETS = (*INPUTS, PLAIN_STRUCTURE)
# A LAMMPS data file names each type's mass; only eam/alloy-style pair styles set their own.
WRITE_OPTIONS = {"lammps-data": {"masses": True}}


def prepare(engine, atoms, output, *, source=None, replace=False):
    from ase.io import write

    if engine == PLAIN_STRUCTURE:
        (filename, format_name), template = PLAIN_STRUCTURE_FILE, None
    else:
        filename, format_name, template, content = INPUTS[engine]
    output.mkdir(parents=True, exist_ok=replace)
    structure = atoms.copy()
    # Velocities (a CONTCAR's last block) are not structure; a recook keeps them with --use.
    structure.set_momenta(None)
    write(output / filename, structure, format=format_name, **WRITE_OPTIONS.get(format_name, {}))
    if template:
        (output / template).write_text(content, encoding="utf-8")
    record = {
        "engine": engine,
        "format": format_name,
        "length_unit": "angstrom",
        "cell": atoms.cell.tolist(),
        "periodicity": atoms.pbc.tolist(),
        "species": atoms.get_chemical_symbols(),
        "source": source,
        "files": {
            name: hashlib.sha256((output / name).read_bytes()).hexdigest()
            for name in (filename, template)
            if name
        },
    }
    (output / "provenance.json").write_text(json.dumps(record, indent=2) + "\n")


COMPLETION_MARKERS = {
    "vasp": "General timing and accounting informations",
    "cp2k": "PROGRAM ENDED AT",
    "lammps": "Total wall time:",
}
THERMO_ROW = re.compile(r"^\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s+")


def inspect_output(engine, path):
    """Scan the whole output line by line; memory stays small however large the file is."""
    with path.open(encoding="utf-8", errors="replace") as stream:
        if engine == "gpumd":
            rows = sum(bool(THERMO_ROW.match(line)) for line in stream)
            return {
                "numeric_rows": rows,
                "completion": "thermo rows do not establish job completion",
            }
        marker = COMPLETION_MARKERS[engine]
        return {"completion_marker_seen": any(marker in line for line in stream)}


def model_metadata(path):
    with path.open(encoding="utf-8") as stream:
        fields = stream.readline(4096).split()
    if len(fields) < 3 or not re.fullmatch(r"nep[345](?:_[a-z0-9]+)*", fields[0]):
        raise ValueError("expected a text NEP model header")
    count = int(fields[1])
    if count < 1 or count != len(fields[2:]):
        raise ValueError("NEP header has inconsistent species count")
    return {"format": fields[0], "species": fields[2:], "bytes": path.stat().st_size}


def inventory():
    results = {}
    for name, item in BACKENDS.items():
        if "command" in item:
            setting = item["setting"]
            executable = shutil.which(config.setting(setting) or item["command"])
            results[name] = {
                "status": "visible" if executable else "awaiting engine installation/access",
                "executable": executable,
                "setting": setting,
            }
        elif "module" in item:
            module = item["module"]
            present = importlib.util.find_spec(module) is not None
            results[name] = {
                "status": "module visible" if present else "awaiting ML environment",
                "module": module,
            }
        else:
            results[name] = {"status": "metadata adapter only", "runtime": item["engine"]}
    return results
