"""Read a library POTCAR's TITEL and ENMAX lines on the cluster, on record.

POTCARs are licensed: MK reads only these two lines, which a chef needs to choose a variant and
a cutoff, and never copies a POTCAR off the cluster.
"""

import re
import shlex
from pathlib import Path
from typing import Any

from materials_kitchen import compute, tasks
from materials_kitchen.cooking import RELATIVE_PATH, cluster_host

INFO_LINES = "TITEL|ENMAX"
ENMAX = re.compile(r"ENMAX\s*=\s*([0-9.]+)")


def library_info(
    root: Path, task_id: str, attempt: int, potcar_set: str, elements: list[str]
) -> dict[str, Any]:
    """Each element's TITEL and ENMAX (eV) from the named library set."""
    for name in [potcar_set, *elements]:
        if not RELATIVE_PATH.fullmatch(name) or "/" in name:
            raise ValueError(f"{name!r} is not a plain POTCAR set or element name")
    library = f"{compute.remote_root()}/{compute.POTCAR_LIBRARY}/{potcar_set}"
    files = [f"{library}/{element}/POTCAR" for element in elements]
    line = f"grep -H -E {shlex.quote(INFO_LINES)} {' '.join(files)}"
    output = compute.remote_run(cluster_host(), line)
    info = {element: _parse(output, path) for element, path in zip(elements, files, strict=True)}
    arguments = {"potcar_set": potcar_set, "elements": elements}
    tasks.record(root, task_id, attempt, "potcar-info", arguments=arguments, result=info)
    return {"task": task_id, "potcar_set": potcar_set, "elements": info}


def _parse(output: str, path: str) -> dict[str, Any]:
    lines = [line.split(":", 1)[1] for line in output.splitlines() if line.startswith(f"{path}:")]
    titel = next((line.split("=", 1)[1].strip() for line in lines if "TITEL" in line), None)
    enmax = next((ENMAX.search(line) for line in lines if ENMAX.search(line)), None)
    if titel is None or enmax is None:
        raise ValueError(f"{path} has no TITEL or ENMAX line")
    return {"titel": titel, "enmax_eV": float(enmax[1])}
