"""Engine file adapters and read-only compute inspection."""

import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

BACKENDS = json.loads(Path(__file__).with_name("backends.json").read_text())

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
    (output / template).write_text(content)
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
            executable = shutil.which(os.environ.get(setting, item["command"]))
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


def compute_inventory():
    """Check configured engine names on the approved remote host."""
    host = os.environ.get("MATERIALS_COMPUTE_SSH")
    if not host:
        return {"status": "pending", "reason": "configure MATERIALS_COMPUTE_SSH"}
    remote = {}
    for name, item in BACKENDS.items():
        if "command" not in item:
            continue
        binary = os.environ.get(f"REMOTE_{item['setting']}", item["command"])
        if binary.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_./+-]+", binary):
            raise ValueError("remote executable must be a command name or path")
        remote[name] = remote_read(host, ["command", "-v", binary])
    return remote


def remote_read(host, command):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", host):
        raise ValueError("use an SSH config alias or user@hostname")
    return read_command(
        [
            "ssh",
            "-oBatchMode=yes",
            "-oConnectTimeout=8",
            "-oStrictHostKeyChecking=yes",
            host,
            shlex.join(command),
        ]
    )


def scheduler_check(job_id=None):
    if job_id is not None and not re.fullmatch(r"[0-9]+(?:_[0-9]+)?", job_id):
        raise ValueError("expected a numeric Slurm job ID or array element")
    command = (
        ["squeue", "--noheader", "--jobs", job_id, "--format=%i|%T|%M"]
        if job_id
        else ["sinfo", "--noheader", "--format=%P|%a|%l|%D|%G"]
    )
    host = os.environ.get("MATERIALS_COMPUTE_SSH")
    if host:
        return remote_read(host, command)
    if not shutil.which(command[0]):
        return {"status": "pending", "reason": "configure SSH access or local Slurm client"}
    return read_command(command)


def read_command(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "failed", "reason": type(exc).__name__}
    if result.returncode:
        return {
            "status": "failed",
            "reason": result.stderr[:500].strip(),
            "exit": result.returncode,
        }
    return {"status": "verified read-only", "rows": result.stdout.splitlines()[:20]}


class MockJobs:
    """Exercise job IDs and budget reservations without a scheduler or engine."""

    def __init__(self, cpu_hours, gpu_hours):
        self.remaining = [cpu_hours, gpu_hours]
        self.jobs = {}

    def submit(self, cpu_hours, gpu_hours):
        requested = [cpu_hours, gpu_hours]
        if any(
            want < 0 or want > left for want, left in zip(requested, self.remaining, strict=True)
        ):
            raise ValueError("job exceeds budget or has an invalid reservation")
        self.remaining = [left - want for want, left in zip(requested, self.remaining, strict=True)]
        job = f"mock-{len(self.jobs) + 1}"
        self.jobs[job] = {"state": "pending", "logs": [], "outputs": [], "reserved": requested}
        return job

    def cancel(self, job):
        record = self.jobs[job]
        if record["state"] != "pending":
            raise ValueError("only pending mock jobs can be canceled")
        record["state"] = "canceled"
        self.remaining = [
            left + reserved
            for left, reserved in zip(self.remaining, record["reserved"], strict=True)
        ]
