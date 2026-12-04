"""The `mk` command line: argument parsing and one handler per subcommand."""

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from materials_kitchen import checks, compute, engines, pinned, sources, storage

PACKAGE_NAME = "materials_kitchen"
FULL_EXTRA_HINT = "install the full extra with `uv sync --all-extras`"
MODEL_REPOSITORIES = ("mace", "chgnet", "sevennet", "nep")
PROBE_WORKERS = 8
UNREADY_STATUSES = {"failed", "pending"}
USAGE_ERROR = 2


def handle_init(args: argparse.Namespace) -> dict[str, Any]:
    return {"storage": str(storage.ensure_layout())}


def handle_catalog(args: argparse.Namespace) -> dict[str, Any]:
    from materials_kitchen.models import REPOSITORIES

    return {
        "sources": sources.CATALOG,
        "backends": engines.BACKENDS,
        "model_repositories": REPOSITORIES,
    }


def handle_inventory(args: argparse.Namespace) -> dict[str, Any]:
    return engines.inventory()


def handle_remote_inventory(args: argparse.Namespace) -> dict[str, Any]:
    return compute.compute_inventory()


def handle_scheduler(args: argparse.Namespace) -> dict[str, Any]:
    return compute.scheduler_check(args.job_id)


def handle_fetch_pinned(args: argparse.Namespace) -> dict[str, Any]:
    return pinned.fetch_pinned_files()


def handle_task(args: argparse.Namespace) -> dict[str, Any]:
    return {"task": str(storage.create_task(storage.ensure_layout(), args.id))}


def handle_models(args: argparse.Namespace) -> dict[str, Any]:
    from materials_kitchen import models

    if args.model_command == "repos":
        return {
            "repositories": models.REPOSITORIES,
            "weights_downloaded": False,
            "inference_performed": False,
        }
    if args.model_command == "browse":
        return models.browse(
            args.repository, page=args.page, limit=args.limit, path=args.path, ref=args.ref
        )
    return models.plan(
        args.repository,
        tag=args.tag,
        asset=args.asset,
        path=args.path,
        ref=args.ref,
        save=args.save,
    )


def handle_prepare(args: argparse.Namespace) -> dict[str, Any]:
    from ase.io import read

    with args.file.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    origin = {"filename": args.file.name, "sha256": digest}
    engines.prepare(args.engine, read(args.file), args.output, source=origin)
    return {"template_directory": str(args.output)}


def handle_inspect_output(args: argparse.Namespace) -> dict[str, Any]:
    return engines.inspect_output(args.engine, args.file)


def handle_inspect_nep(args: argparse.Namespace) -> dict[str, Any]:
    return engines.model_metadata(args.file)


def handle_check(args: argparse.Namespace) -> dict[str, Any]:
    result = {
        "checked_at": storage.utc_now(),
        "local": checks.run_local_checks(),
        "engines": engines.inventory(),
        "scheduler": compute.scheduler_check(),
    }
    if args.online:
        with concurrent.futures.ThreadPoolExecutor(max_workers=PROBE_WORKERS) as executor:
            statuses = executor.map(lambda name: sources.get(name).probe(), sources.CATALOG)
            result["sources"] = dict(zip(sources.CATALOG, statuses, strict=True))
    return result


def handle_source(args: argparse.Namespace) -> dict[str, Any]:
    source = sources.get(args.id)
    is_folder = isinstance(source, sources.FolderSource)
    if args.file and not is_folder:
        raise ValueError("--file selects an item from a configured folder source")
    if is_folder and (args.url or args.param):
        raise ValueError("folder sources use --file")
    if args.file:
        return _retrieved(args, source, source.read_file(args.file), "configured local folder")
    if args.url or args.param or args.save and source.entry["probe"]:
        sample = source.fetch(url=args.url, params=_parse_params(args.param))
        return _retrieved(args, source, sample.payload, sample.host)
    if args.save:
        raise ValueError("specify a selected file or a bounded query when saving")
    result = source.probe()
    if is_folder and source.discloses_names and result["status"] == "verified directory":
        result["sample_names"] = source.list_names()
    return result


def _parse_params(parameters: list[str]) -> dict[str, str]:
    if any("=" not in parameter for parameter in parameters):
        raise ValueError("expected --param KEY=VALUE")
    return dict(parameter.split("=", 1) for parameter in parameters)


def _retrieved(
    args: argparse.Namespace, source: sources.Source, payload: bytes, origin: str
) -> dict[str, Any]:
    result = {
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "origin": origin,
    }
    if args.save:
        root = storage.ensure_layout()
        bundle = storage.save_sample(root, args.id, _identifier(args, source), payload, origin)
        result["bundle"] = str(bundle)
    return result


def _identifier(args: argparse.Namespace, source: sources.Source) -> str:
    # Query strings may carry signed keys, so a URL is recorded by its path alone.
    if args.url:
        return urlsplit(args.url).path
    return args.file or ("custom API query" if args.param else source.entry["example"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mk", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    simple = {
        "init": handle_init,
        "catalog": handle_catalog,
        "inventory": handle_inventory,
        "remote-inventory": handle_remote_inventory,
    }
    for name, handler in simple.items():
        commands.add_parser(name).set_defaults(handler=handler)
    commands.add_parser("source-report").set_defaults(handler=None)
    commands.add_parser("fetch-pinned", aliases=["stock"]).set_defaults(handler=handle_fetch_pinned)
    _add_models_parser(commands)
    task = commands.add_parser("task")
    task.add_argument("id")
    task.set_defaults(handler=handle_task)
    check = commands.add_parser("check")
    check.add_argument("--online", action="store_true")
    check.set_defaults(handler=handle_check)
    _add_source_parser(commands)
    _add_engine_parsers(commands)
    scheduler = commands.add_parser("scheduler")
    scheduler.add_argument("--job-id")
    scheduler.set_defaults(handler=handle_scheduler)
    return parser


def _add_models_parser(commands: argparse._SubParsersAction) -> None:
    models = commands.add_parser(
        "models", help="Browse repository metadata; never download weights or run inference"
    )
    models.set_defaults(handler=handle_models)
    model_commands = models.add_subparsers(dest="model_command", required=True)
    model_commands.add_parser("repos")
    browse = model_commands.add_parser("browse")
    browse.add_argument("repository", choices=MODEL_REPOSITORIES)
    browse.add_argument("--page", type=int, default=1)
    browse.add_argument("--limit", type=int, default=5)
    browse.add_argument("--path", default="")
    browse.add_argument("--ref", default="HEAD")
    plan = model_commands.add_parser("plan")
    plan.add_argument("repository", choices=MODEL_REPOSITORIES)
    plan.add_argument("--tag")
    plan.add_argument("--asset")
    plan.add_argument("--path")
    plan.add_argument("--ref", default="HEAD")
    plan.add_argument("--save", action="store_true")


def _add_source_parser(commands: argparse._SubParsersAction) -> None:
    source = commands.add_parser("source")
    source.add_argument("id", choices=sources.CATALOG)
    source.add_argument("--url")
    source.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")
    source.add_argument("--file", help="read a selected file from a configured local source")
    source.add_argument("--save", action="store_true")
    source.set_defaults(handler=handle_source)


def _add_engine_parsers(commands: argparse._SubParsersAction) -> None:
    prepare = commands.add_parser("prepare")
    prepare.add_argument("engine", choices=engines.INPUTS)
    prepare.add_argument("file", type=Path)
    prepare.add_argument("output", type=Path)
    prepare.set_defaults(handler=handle_prepare)
    inspect = commands.add_parser("inspect-output")
    inspect.add_argument("engine", choices=engines.INPUTS)
    inspect.add_argument("file", type=Path)
    inspect.set_defaults(handler=handle_inspect_output)
    nep = commands.add_parser("inspect-nep")
    nep.add_argument("file", type=Path)
    nep.set_defaults(handler=handle_inspect_nep)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "source-report":
        from materials_kitchen import source_report

        return source_report.main()
    try:
        result = args.handler(args)
    except ModuleNotFoundError as exc:
        if (exc.name or "").startswith(PACKAGE_NAME):
            raise
        parser.exit(USAGE_ERROR, f"{exc.name} is not installed; {FULL_EXTRA_HINT}\n")
    except (sources.Pending, ValueError, OSError, checks.LocalCheckFailed) as exc:
        parser.exit(USAGE_ERROR, f"{exc}\n")
    print(json.dumps(result, indent=2))
    return int(result.get("status") in UNREADY_STATUSES)
