"""Install the shared preparation/analysis environment from committed locks."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import venv
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def python_in(folder):
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="also run fixture-only infrastructure checks"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 12):  # noqa: UP036 - invoked by arbitrary interpreters
        parser.error("run this setup with Python 3.12 or newer")
    provenance = ROOT / ".kitchen/provenance"
    provenance.mkdir(parents=True, exist_ok=True)
    record_path = provenance / "python-environment.json"
    record = {
        "checked_at": datetime.now(UTC).isoformat(),
        "host": platform.node(),
        "platform": platform.platform(),
        "status": "preparing",
        "scope": "shared preparation and analysis; no model runtime",
        "locks": {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in ("pyproject.toml", "uv.lock", "requirements-tools.lock")
        },
    }

    def save():
        record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")

    save()
    try:
        tools = ROOT / ".kitchen/tools-env"
        if not python_in(tools).exists():
            venv.EnvBuilder(with_pip=True).create(tools)
        record["stage"] = "setup tooling"
        save()
        subprocess.run(
            [
                str(python_in(tools)),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                "--require-hashes",
                "--only-binary",
                ":all:",
                "--index-url",
                "https://pypi.org/simple",
                "-r",
                str(ROOT / "requirements-tools.lock"),
            ],
            check=True,
            cwd=ROOT,
        )
        uv = tools / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
        record["uv"] = subprocess.check_output([str(uv), "--version"], text=True).strip()
        environment = os.environ.copy()
        environment["UV_PROJECT_ENVIRONMENT"] = str(ROOT / ".venv")
        environment.setdefault("UV_CACHE_DIR", str(ROOT / ".uv-cache"))
        record["stage"] = "locked project sync"
        save()
        subprocess.run(
            [
                str(uv),
                "sync",
                "--locked",
                "--python",
                sys._base_executable,
                "--no-python-downloads",
                "--project",
                str(ROOT),
            ],
            check=True,
            cwd=ROOT,
            env=environment,
        )
        python = python_in(ROOT / ".venv")
        record["python"] = str(python)
        record["stage"] = "imports and dependency record"
        save()
        probe = """
import importlib, importlib.metadata, json, sys
modules = {'ase':'ase.io', 'pymatgen':'pymatgen.core', 'spglib':'spglib',
           'numpy':'numpy', 'pandas':'pandas', 'pyarrow':'pyarrow.parquet',
           'matplotlib':'matplotlib.pyplot', 'h5py':'h5py',
           'scikit-learn':'sklearn', 'requests':'requests'}
versions = {}
for package, module in modules.items():
    importlib.import_module(module)
    versions[package] = importlib.metadata.version(package)
print(json.dumps({'python_version':sys.version, 'versions':versions}))
"""
        environment.setdefault("MPLCONFIGDIR", str(ROOT / ".kitchen/cache/matplotlib"))
        imported = subprocess.check_output(
            [str(python), "-B", "-c", probe], text=True, cwd=ROOT, env=environment
        )
        record.update(json.loads(imported))
        installed = subprocess.check_output(
            [
                str(uv),
                "pip",
                "freeze",
                "--python",
                str(python),
            ],
            text=True,
            cwd=ROOT,
            env=environment,
        )
        (provenance / "python-installed.txt").write_text(installed, encoding="utf-8")
        subprocess.run(
            [str(python), "-B", "kitchen.py", "init"], check=True, cwd=ROOT, env=environment
        )
        if args.check:
            record["stage"] = "fixture infrastructure checks"
            save()
            checked = subprocess.check_output(
                [str(python), "-B", "kitchen.py", "check"], text=True, cwd=ROOT, env=environment
            )
            result = json.loads(checked)
            (provenance / "python-infrastructure-check.json").write_text(
                json.dumps(result, indent=2) + "\n", encoding="utf-8"
            )
            if result.get("local", {}).get("status") != "passed":
                raise RuntimeError("local infrastructure checks did not pass")
            record["infrastructure_checks"] = (
                "passed; fixtures only, remote readiness reported separately"
            )
        record["status"] = "ready"
        record.pop("stage", None)
        save()
        print(json.dumps(record, indent=2))
        return 0
    except (OSError, subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
        record["status"] = "incomplete"
        record["error_type"] = type(exc).__name__
        save()
        print("Shared environment setup incomplete; see " + str(record_path), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
