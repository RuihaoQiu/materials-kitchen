"""Command-line entry points for infrastructure and artifact preparation."""

import argparse
import concurrent.futures
import hashlib
import importlib
import importlib.metadata
import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from materials_kitchen import compute, config, engines, sources
from materials_kitchen.paths import FIXTURES_DIR

PACKAGE_NAME = "materials_kitchen"
FULL_EXTRA_HINT = "install the full extra with `uv sync --all-extras`"
LAYOUT = ("raw", "prepared", "models", "results", "cache", "tasks", "provenance")
PUBLIC_SAMPLES = {
    "BASIS_MOLOPT": (
        "cp2k-data",
        "cp2k/cp2k/3d5d2e53f790f2bb141e53f5828b042784dd6017/data/BASIS_MOLOPT",
        "686dd72e7601ee41d4a173e4c7c3946f1e750f03095090f44d3821c180a81a61",
    ),
    "GTH_POTENTIALS": (
        "cp2k-data",
        "cp2k/cp2k/3d5d2e53f790f2bb141e53f5828b042784dd6017/data/GTH_POTENTIALS",
        "5a9bfbc3b37a55917ade4fb704b80546d210d843759b94e3915e74acfc3fafb2",
    ),
    "NEP-README.md": (
        "nep",
        "brucefan1983/GPUMD/d119af1a86b070e42aed65edbe5e795d3f62332b/potentials/nep/readme.md",
        "cbcd74274088d63a00541d192fefc0803f592f2d713b45862a9c0c56b2ef7726",
    ),
}


def now():
    return datetime.now(UTC).isoformat()


def storage(root=None):
    root = root or config.storage_root()
    for name in LAYOUT:
        (root / name).mkdir(parents=True, exist_ok=True)
    return root


def save_sample(root, source, identifier, payload, origin):
    digest = hashlib.sha256(payload).hexdigest()
    # Unique directories keep retrieval provenance separate even for identical bytes.
    bundle = Path(tempfile.mkdtemp(prefix=f"{source}-", dir=root / "raw"))
    artifact = bundle / "artifact"
    artifact.write_bytes(payload)
    record = {
        "source": source,
        "identifier": identifier,
        "origin": origin,
        "sha256": digest,
        "bytes": len(payload),
        "retrieved_at": now(),
    }
    (bundle / "provenance.json").write_text(json.dumps(record, indent=2) + "\n")
    return bundle


def fetch_pinned():
    root = storage()
    ready = {}
    for filename, (source, revision_path, expected) in PUBLIC_SAMPLES.items():
        target = root / "raw" / "pinned" / expected / filename
        url = f"https://raw.githubusercontent.com/{revision_path}"
        if target.exists():
            payload = target.read_bytes()
        else:
            payload, _, _ = sources.remote(source, url=url)
        if hashlib.sha256(payload).hexdigest() != expected:
            raise ValueError(f"checksum mismatch for {filename}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            with target.open("xb") as stream:
                stream.write(payload)
        record = target.parent / "provenance.json"
        if not record.exists():
            record.write_text(
                json.dumps(
                    {
                        "source": source,
                        "url": url,
                        "sha256": expected,
                        "bytes": len(payload),
                        "recorded_at": now(),
                    },
                    indent=2,
                )
                + "\n"
            )
        ready[filename] = str(target)
    return ready


def init_task(root, task):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", task):
        raise ValueError("task ID must contain only letters, digits, underscores or hyphens")
    folder = root / "tasks" / task
    folder.mkdir(exist_ok=False)
    for name in ("code", "inputs", "outputs"):
        (folder / name).mkdir()
    (folder / "task.json").write_text(
        json.dumps(
            {
                "goal": "",
                "constraints": [],
                "budget": {
                    "cpu_hours": None,
                    "gpu_hours": None,
                    "wall_hours": None,
                    "cost": None,
                    "currency": None,
                },
                "sources": [],
                "jobs": [],
                "prepared_artifacts": [],
                "validation": [],
                "created_at": now(),
            },
            indent=2,
        )
        + "\n"
    )
    for name in ("plan", "decisions", "report"):
        (folder / f"{name}.md").write_text(f"# {name.title()}\n")
    return folder


def probe(source):
    item = sources.CATALOG[source]
    try:
        if item["kind"] == "folder":
            entries = sources.list_local(source)
            if source == "vasp-potcar":
                root = sources.folder(source)
                present = (
                    any(
                        p.is_file() and p.resolve().is_relative_to(root)
                        for p in root.glob("*/POTCAR*")
                    )
                    or (root / "POTCAR").is_file()
                )
                if not present:
                    return {
                        "status": "pending",
                        "evidence": "directory readable; no standard POTCAR layout found",
                    }
            return {
                "status": "verified directory",
                "evidence": f"listed {len(entries)} entries (capped at 10)",
            }
        payload, content_type, host = sources.remote(source)
        sources.validate(source, payload, content_type)
        result = {
            "status": "verified sample",
            "evidence": f"{host}, {len(payload)} bytes",
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        if source == "cp2k-data":
            try:
                potential_url = (
                    "https://raw.githubusercontent.com/cp2k/cp2k/master/data/GTH_POTENTIALS"
                )
                potentials, _, _ = sources.remote(source, url=potential_url)
                if b"GTH-PBE" not in potentials:
                    raise ValueError("expected GTH-PBE entries")
                result["evidence"] += "; upstream GTH_POTENTIALS also checked"
                result["potential_sha256"] = hashlib.sha256(potentials).hexdigest()
            except (ValueError, OSError) as exc:
                result["status"] = "partial"
                result["evidence"] += f"; potential check: {exc}"
        return result
    except sources.Pending as exc:
        return {"status": "pending", "evidence": str(exc)}
    except (ValueError, OSError, KeyError, IndexError, TypeError) as exc:
        detail = (
            str(exc)
            if type(exc) in (ValueError, FileNotFoundError, PermissionError)
            else type(exc).__name__
        )
        return {"status": "failed", "evidence": detail}


def local_checks():
    cache = storage() / "cache"
    os.environ.setdefault("XDG_CACHE_HOME", str(cache))
    os.environ.setdefault("MPLCONFIGDIR", str(cache / "matplotlib"))
    import pandas as pd
    from ase.io import read, write
    from pymatgen.io.ase import AseAtomsAdaptor

    packages = {
        "ase": "ase.io",
        "pymatgen": "pymatgen.core",
        "spglib": "spglib",
        "matplotlib": "matplotlib.pyplot",
        "pandas": "pandas",
        "pyarrow": "pyarrow.parquet",
        "scikit-learn": "sklearn",
        "h5py": "h5py",
        "requests": "requests",
    }
    versions = {
        name: importlib.metadata.version(name)
        for name, module in packages.items()
        if importlib.import_module(module)
    }
    with tempfile.TemporaryDirectory(dir=storage() / "cache") as temporary:
        root = storage(Path(temporary))
        fixture = FIXTURES_DIR / "structure.extxyz"
        bundle = save_sample(
            root, "fixtures", fixture.name, fixture.read_bytes(), "repository fixture"
        )
        record = json.loads((bundle / "provenance.json").read_text(encoding="utf-8"))
        assert record["sha256"] == hashlib.sha256((bundle / "artifact").read_bytes()).hexdigest()
        atoms = read(bundle / "artifact", format="extxyz")
        assert AseAtomsAdaptor.get_structure(atoms).composition.num_atoms == len(atoms) == 2
        cif = root / "prepared" / "structure.cif"
        write(cif, atoms)
        assert read(cif).get_chemical_symbols() == atoms.get_chemical_symbols()
        for engine, (filename, format_name, template, _) in engines.INPUTS.items():
            output = root / "prepared" / engine
            engines.prepare(engine, atoms, output)
            assert len(read(output / filename, format=format_name)) == len(atoms)
            assert (output / template).stat().st_size > 0
            result = engines.inspect_output(engine, FIXTURES_DIR / f"{engine}.out")
            assert result.get("completion_marker_seen") or result.get("numeric_rows") == 2
        frame = pd.DataFrame({"artifact": ["fixture"], "bytes": [record["bytes"]]})
        table = root / "results" / "metadata.parquet"
        frame.to_parquet(table)
        assert pd.read_parquet(table).equals(frame)
        assert engines.model_metadata(FIXTURES_DIR / "nep.header")["species"] == ["Si"]
        task = init_task(root, "readiness-fixture")
        assert json.loads((task / "task.json").read_text(encoding="utf-8"))["jobs"] == []
        jobs = compute.MockJobs(cpu_hours=2, gpu_hours=1)
        job = jobs.submit(1, 1)
        try:
            jobs.submit(1, 1)
        except ValueError:
            pass
        else:
            raise AssertionError("mock scheduler accepted an over-budget job")
        jobs.cancel(job)
        assert jobs.jobs[job]["state"] == "canceled" and jobs.remaining == [2, 1]
    return {
        "status": "passed",
        "versions": versions,
        "checks": [
            "artifact checksum and provenance",
            "ASE/pymatgen and CIF round-trip",
            "four engine input and output fixtures",
            "Parquet round-trip",
            "NEP header",
            "task layout and mock scheduler budget",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "catalog", "inventory", "remote-inventory", "source-report"):
        commands.add_parser(name)
    commands.add_parser("fetch-pinned", aliases=["stock"])
    model_repos = commands.add_parser(
        "models", help="Browse repository metadata; never download weights or run inference"
    )
    model_commands = model_repos.add_subparsers(dest="model_command", required=True)
    model_commands.add_parser("repos")
    browse_models = model_commands.add_parser("browse")
    browse_models.add_argument("repository", choices=("mace", "chgnet", "sevennet", "nep"))
    browse_models.add_argument("--page", type=int, default=1)
    browse_models.add_argument("--limit", type=int, default=5)
    browse_models.add_argument("--path", default="")
    browse_models.add_argument("--ref", default="HEAD")
    plan_model = model_commands.add_parser("plan")
    plan_model.add_argument("repository", choices=("mace", "chgnet", "sevennet", "nep"))
    plan_model.add_argument("--tag")
    plan_model.add_argument("--asset")
    plan_model.add_argument("--path")
    plan_model.add_argument("--ref", default="HEAD")
    plan_model.add_argument("--save", action="store_true")
    task = commands.add_parser("task")
    task.add_argument("id")
    check = commands.add_parser("check")
    check.add_argument("--online", action="store_true")
    source = commands.add_parser("source")
    source.add_argument("id", choices=sources.CATALOG)
    source.add_argument("--url")
    source.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")
    source.add_argument("--file", help="read a selected file from a configured local source")
    source.add_argument("--save", action="store_true")
    prepare = commands.add_parser("prepare")
    prepare.add_argument("engine", choices=engines.INPUTS)
    prepare.add_argument("file", type=Path)
    prepare.add_argument("output", type=Path)
    inspect = commands.add_parser("inspect-output")
    inspect.add_argument("engine", choices=engines.INPUTS)
    inspect.add_argument("file", type=Path)
    model = commands.add_parser("inspect-nep")
    model.add_argument("file", type=Path)
    scheduler = commands.add_parser("scheduler")
    scheduler.add_argument("--job-id")
    args = parser.parse_args()
    if args.command == "source-report":
        from materials_kitchen import source_report

        return source_report.main()
    try:
        if args.command == "models":
            from materials_kitchen import models

            if args.model_command == "repos":
                result = {
                    "repositories": models.REPOSITORIES,
                    "weights_downloaded": False,
                    "inference_performed": False,
                }
            elif args.model_command == "browse":
                result = models.browse(
                    args.repository, page=args.page, limit=args.limit, path=args.path, ref=args.ref
                )
            else:
                result = models.plan(
                    args.repository,
                    tag=args.tag,
                    asset=args.asset,
                    path=args.path,
                    ref=args.ref,
                    save=args.save,
                )
        elif args.command == "init":
            result = {"storage": str(storage())}
        elif args.command in ("fetch-pinned", "stock"):
            result = fetch_pinned()
        elif args.command == "task":
            result = {"task": str(init_task(storage(), args.id))}
        elif args.command == "catalog":
            from materials_kitchen.models import REPOSITORIES

            result = {
                "sources": sources.CATALOG,
                "backends": engines.BACKENDS,
                "model_repositories": REPOSITORIES,
            }
        elif args.command == "inventory":
            result = engines.inventory()
        elif args.command == "remote-inventory":
            result = compute.compute_inventory()
        elif args.command == "scheduler":
            result = compute.scheduler_check(args.job_id)
        elif args.command == "inspect-output":
            result = engines.inspect_output(args.engine, args.file)
        elif args.command == "inspect-nep":
            result = engines.model_metadata(args.file)
        elif args.command == "prepare":
            from ase.io import read

            with args.file.open("rb") as stream:
                source = {
                    "filename": args.file.name,
                    "sha256": hashlib.file_digest(stream, "sha256").hexdigest(),
                }
            engines.prepare(args.engine, read(args.file), args.output, source=source)
            result = {"template_directory": str(args.output)}
        elif args.command == "check":
            result = {
                "checked_at": now(),
                "local": local_checks(),
                "engines": engines.inventory(),
                "scheduler": compute.scheduler_check(),
            }
            if args.online:
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
                    result["sources"] = dict(
                        zip(sources.CATALOG, executor.map(probe, sources.CATALOG), strict=True)
                    )
        else:
            item = sources.CATALOG[args.id]
            if args.file and item["kind"] != "folder":
                raise ValueError("--file selects an item from a configured folder source")
            if item["kind"] == "folder" and (args.url or args.param):
                raise ValueError("folder sources use --file")
            if args.id == "vasp-potcar" and args.file:
                raise ValueError("licensed VASP files are presence-checked only")
            if args.file:
                payload = sources.local_file(args.id, args.file)
                origin = "configured local folder"
            elif args.url or args.param or args.save and item["probe"]:
                params = dict(parameter.split("=", 1) for parameter in args.param)
                payload, _, origin = sources.remote(args.id, url=args.url, params=params)
            elif args.save:
                raise ValueError("specify a selected file or a bounded query when saving")
            else:
                payload = None
                result = probe(args.id)
                if (
                    item["kind"] == "folder"
                    and result["status"] == "verified directory"
                    and args.id != "vasp-potcar"
                ):
                    result["sample_names"] = sources.list_local(args.id)
            if payload is not None:
                result = {
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "origin": origin,
                }
                if args.save:
                    identifier = (
                        args.file
                        or args.url
                        or ("custom API query" if args.param else item["example"])
                    )
                    # Query strings may carry signed keys. Preserve an explicit safe identifier.
                    if args.url:
                        from urllib.parse import urlsplit

                        identifier = urlsplit(args.url).path
                    result["bundle"] = str(
                        save_sample(storage(), args.id, identifier, payload, origin)
                    )
    except ModuleNotFoundError as exc:
        if (exc.name or "").startswith(PACKAGE_NAME):
            raise
        parser.exit(2, f"{exc.name} is not installed; {FULL_EXTRA_HINT}\n")
    except (sources.Pending, ValueError, OSError) as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps(result, indent=2))
    return int(result.get("status") in {"failed", "pending"})


if __name__ == "__main__":
    raise SystemExit(main())
