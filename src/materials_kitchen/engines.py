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


def prepare(engine, atoms, output, *, source=None):
    from ase.io import write

    filename, format_name, template, content = INPUTS[engine]
    output.mkdir(parents=True, exist_ok=False)
    write(output / filename, atoms, format=format_name)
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
        },
    }
    (output / "provenance.json").write_text(json.dumps(record, indent=2) + "\n")


def inspect_output(engine, path):
    import io

    with path.open(encoding="utf-8", errors="replace") as stream:
        # Bound inspection to a prefix and disclose truncation in the result.
        content = stream.read(2 * 1024 * 1024 + 1)
    capped = len(content) > 2 * 1024 * 1024
    content = content[: 2 * 1024 * 1024]
    patterns = {
        "vasp": r"General timing and accounting informations",
        "cp2k": r"PROGRAM ENDED AT",
        "lammps": r"Total wall time:",
        "gpumd": r"^\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\s+",
    }
    if engine == "gpumd":
        result = {
            "numeric_rows": sum(
                bool(re.match(patterns[engine], line)) for line in io.StringIO(content)
            ),
            "completion": "thermo rows do not establish job completion",
        }
    else:
        result = {"completion_marker_seen": bool(re.search(patterns[engine], content))}
    return {**result, "prefix_truncated": capped}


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
