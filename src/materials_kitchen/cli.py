"""The `mk` command line: argument parsing and one handler per subcommand."""

import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from materials_kitchen import (
    attempts,
    checks,
    compute,
    config,
    cooking,
    engines,
    estimates,
    pinned,
    potcars,
    results,
    sources,
    storage,
    structures,
    task_index,
    tasks,
    tool_runs,
    watch,
)

PACKAGE_NAME = "materials_kitchen"
FULL_EXTRA_HINT = "install the full extra with `uv sync --all-extras`"
MODEL_REPOSITORIES = ("mace", "chgnet", "sevennet", "nep")
# Where `mk models plan --task` keeps a plan, inside the task's folder.
MODEL_PLANS = "model-plans"
PROBE_WORKERS = 8
UNREADY_STATUSES = {"failed", "pending"}
USAGE_ERROR = 2
REDACTED = "<redacted>"
SECRET_PARAMETER = re.compile(r"key|token|secret|password|signature", re.IGNORECASE)


def handle_init(args: argparse.Namespace) -> dict[str, Any]:
    return {"storage": str(storage.ensure_layout())}


def handle_settings(args: argparse.Namespace) -> dict[str, Any]:
    return {"settings": config.setting_sources()}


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


def handle_submit(args: argparse.Namespace) -> dict[str, Any]:
    return cooking.submit(*_script_context(args), args.potcar_set)


def handle_queues(args: argparse.Namespace) -> dict[str, Any]:
    return {"queues": cooking.queues()}


def handle_preview(args: argparse.Namespace) -> dict[str, Any]:
    return cooking.preview(*_script_context(args))


def handle_status(args: argparse.Namespace) -> dict[str, Any]:
    return cooking.status(*_task_context(args), wait_minutes=args.wait)


def handle_collect(args: argparse.Namespace) -> dict[str, Any]:
    return cooking.collect(*_task_context(args), args.files)


def handle_remote_read(args: argparse.Namespace) -> dict[str, Any]:
    """Print the remote output as plain text, then return the record of the read."""
    result = cooking.read_run_folder(*_task_context(args), args.remote_command)
    output = result.pop("output")
    sys.stdout.write(output if output.endswith("\n") or not output else output + "\n")
    return result


def handle_potcar_info(args: argparse.Namespace) -> dict[str, Any]:
    return potcars.library_info(*_task_context(args), args.potcar_set, args.elements)


def handle_tool_run(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    return tool_runs.run(root, args.task, args.tool, args.input, args.files)


def handle_cancel(args: argparse.Namespace) -> dict[str, Any]:
    return cooking.cancel(*_task_context(args))


def handle_fetch_pinned(args: argparse.Namespace) -> dict[str, Any]:
    return pinned.fetch_pinned_files()


def handle_watch(args: argparse.Namespace) -> dict[str, Any]:
    with watch.create_server(storage.ensure_layout(), port=args.port) as server:
        address = f"http://localhost:{server.server_port}/"
        print(f"live page: {address} (Ctrl-C stops it)", file=sys.stderr, flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return {"address": address, "stopped": True}


def handle_task_new(args: argparse.Namespace) -> dict[str, Any]:
    folder = tasks.create_task(storage.ensure_layout(), args.id, goal=args.goal)
    return {"task": args.id, "folder": str(folder), "attempt": tasks.FIRST_ATTEMPT}


def handle_task_drop(args: argparse.Namespace) -> dict[str, Any]:
    entry = tasks.drop_task(storage.ensure_layout(), args.id, args.reason)
    return {"task": args.id, "dropped": entry["time"], "reason": args.reason}


def handle_task_list(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    return {"folder": str(root / "tasks"), "tasks": task_index.task_rows(root, args.ids)}


def handle_task_show(args: argparse.Namespace) -> dict[str, Any]:
    return tasks.summary(storage.ensure_layout(), args.id)


def handle_attempt_new(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    number = attempts.recook(
        root,
        args.task,
        change=args.change,
        reason=args.reason,
        derived_from=args.from_attempt,
        empty=args.empty,
        uses=tuple(args.use),
        remote_uses=tuple(args.use_remote),
    )
    folder = tasks.attempt_folder(root, args.task, number)
    shown = {"task": args.task, "attempt": number, "inputs": str(folder / "inputs")}
    remote = attempts.remote_uses_of(folder)
    return shown | ({"remote_uses": remote} if remote else {})


def handle_attempt_correct(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    attempt = tasks.resolve_attempt(root, args.task, args.attempt)
    details = attempts.correct(root, args.task, attempt, change=args.change, reason=args.reason)
    return {"task": args.task, "attempt": attempt, "record": details}


def handle_attempt_outcome(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    attempt = tasks.resolve_attempt(root, args.task, args.attempt)
    outcome = attempts.record_outcome(root, args.task, attempt, args.verdict, args.note)
    return {"task": args.task, "attempt": attempt, "outcome": outcome}


def handle_attempt_estimate(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    attempt = tasks.resolve_attempt(root, args.task, args.attempt)
    estimate = estimates.record_estimate(
        root,
        args.task,
        attempt,
        minutes=args.minutes,
        basis=args.basis,
        expect=args.expect,
        steps=args.steps,
        progress=args.progress,
    )
    return {"task": args.task, "attempt": attempt, "estimate": estimate}


def handle_attempt_result(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    attempt = tasks.resolve_attempt(root, args.task, args.attempt)
    result = results.record_result(root, args.task, attempt, args.file)
    return {"task": args.task, "attempt": attempt, "recorded": sorted(result)}


def handle_attempt_compare(args: argparse.Namespace) -> dict[str, Any]:
    return attempts.compare(storage.ensure_layout(), args.task, args.first, args.second)


def handle_attempt_add(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    attempt = tasks.resolve_attempt(root, args.task, args.attempt)
    added = tasks.add_input(root, args.task, attempt, args.bundle, args.name)
    return {"task": args.task, "attempt": attempt, "added": str(added)}


def handle_attempt_record(args: argparse.Namespace) -> dict[str, Any]:
    root = storage.ensure_layout()
    if args.from_task:
        paths = tasks.task_files(root, args.from_task, args.paths)
        attempt = tasks.resolve_attempt(root, args.task, args.attempt)
        arguments = {"from_task": args.from_task}
    else:
        paths = tasks.task_files(root, args.task, args.paths)
        attempt = tasks.attempt_for(root, args.task, args.attempt, paths)
        arguments = {}
    records = [record for listed in args.record for record in listed.split(",") if record]
    links = structures.derivation(args.derived_from, records)
    if links:
        arguments["derived_from"] = links
    files = tasks.file_records(root, paths)
    artifacts = tasks.file_records(root, [bundle / "artifact" for bundle in args.derived_from])
    tasks.record(
        root, args.task, attempt, "record", inputs=artifacts, outputs=files, arguments=arguments
    )
    return {"task": args.task, "attempt": attempt, "recorded": files} | arguments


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
    context = _task_context(args)
    selection = {"tag": args.tag, "asset": args.asset, "path": args.path, "ref": args.ref}
    directory = tasks.task_folder(*context[:2]) / MODEL_PLANS if context else None
    result = models.plan(
        args.repository, **selection, save=args.save or bool(context), directory=directory
    )
    if context:
        root, task_id, attempt = context
        outputs = tasks.file_records(root, [Path(result["plan_file"])])
        arguments = {"repository": args.repository} | selection
        tasks.record(root, task_id, attempt, "model-plan", outputs=outputs, arguments=arguments)
    return result


def handle_prepare(args: argparse.Namespace) -> dict[str, Any]:
    context = _task_context(args)
    output = _prepare_destination(args, context)
    loaded = structures.load(
        args.file, record=args.record, format_name=args.format, derived_from=args.derived_from
    )
    engines.prepare(args.engine, loaded.atoms, output, source=loaded.origin, replace=args.replace)
    if context:
        root, task_id, attempt = context
        arguments = {"engine": args.engine} | (
            {"record": loaded.origin["record"]} if "record" in loaded.origin else {}
        )
        tasks.record(
            root,
            task_id,
            attempt,
            "prepare",
            inputs=tasks.file_records(root, loaded.files),
            outputs=tasks.file_records(root, [output]),
            arguments=arguments,
        )
    return {"template_directory": str(output)}


def _prepare_destination(args: argparse.Namespace, context: tuple | None) -> Path:
    output = _prepare_folder(args, context)
    if output.exists() and not args.replace:
        raise ValueError(f"{output} is already prepared; --replace rewrites its structure")
    if args.replace and context and _was_submitted(*context):
        root, task_id, attempt = context
        raise ValueError(
            f"attempt {attempt} of {task_id} was submitted; start a new one with mk attempt new"
        )
    return output


def _prepare_folder(args: argparse.Namespace, context: tuple | None) -> Path:
    if context is None:
        if args.output is None:
            raise ValueError("give an output directory, or --task to prepare into an attempt")
        return args.output
    if args.output is not None:
        raise ValueError("with --task, inputs are prepared into the attempt; omit the output")
    root, task_id, attempt = context
    return tasks.attempt_folder(root, task_id, attempt) / "inputs" / args.engine


def _was_submitted(root: Path, task_id: str, attempt: int) -> bool:
    entries = tasks.ledger_entries(root, task_id)
    return any(e["action"] == "submit" and e["attempt"] == attempt for e in entries)


def handle_inspect_output(args: argparse.Namespace) -> dict[str, Any]:
    context = _task_context(args)
    result = engines.inspect_output(args.engine, args.file)
    _record_inspection(context, "inspect-output", args.file, result, {"engine": args.engine})
    return result


def handle_inspect_nep(args: argparse.Namespace) -> dict[str, Any]:
    context = _task_context(args)
    result = engines.model_metadata(args.file)
    _record_inspection(context, "inspect-nep", args.file, result, {})
    return result


def _record_inspection(
    context: tuple | None, action: str, path: Path, result: dict, arguments: dict
) -> None:
    if context:
        root, task_id, attempt = context
        inputs = tasks.file_records(root, [path])
        tasks.record(
            root, task_id, attempt, action, inputs=inputs, arguments=arguments, result=result
        )


def _script_context(args: argparse.Namespace) -> tuple[Path, str, int, Path]:
    """Find the job script inside the task; its attempt is the one asked for or its path names."""
    root = storage.ensure_layout()
    script = tasks.task_paths(root, args.task, [args.script])[0]
    return root, args.task, tasks.attempt_for(root, args.task, args.attempt, [script]), script


def _task_context(args: argparse.Namespace) -> tuple[Path, str, int] | None:
    """Resolve --task/--attempt before any work, so a bad task never half-runs a command."""
    if args.task is None:
        if args.attempt is not None:
            raise ValueError("--attempt requires --task")
        return None
    root = storage.ensure_layout()
    return root, args.task, tasks.resolve_attempt(root, args.task, args.attempt)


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
    if args.task and not args.save:
        raise ValueError("--task records saved retrievals; add --save")
    context = _task_context(args)
    source = sources.get(args.id)
    is_folder = isinstance(source, sources.FolderSource)
    if args.file and not is_folder:
        raise ValueError("--file selects an item from a configured folder source")
    if is_folder and (args.url or args.param):
        raise ValueError("folder sources use --file")
    if args.file:
        payload = source.read_file(args.file)
        return _retrieved(args, source, payload, "configured local folder", context)
    if args.url or args.param or args.save and source.entry["probe"]:
        sample = source.fetch(url=args.url, params=_parse_params(args.param))
        return _retrieved(args, source, sample.payload, sample.host, context)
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
    args: argparse.Namespace,
    source: sources.Source,
    payload: bytes,
    origin: str,
    context: tuple[Path, str, int] | None,
) -> dict[str, Any]:
    result = {
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "origin": origin,
    }
    details = source.provenance_details(payload, _parse_params(args.param))
    result |= details
    if args.save:
        root = storage.ensure_layout()
        identifier = _identifier(args, source)
        bundle = storage.save_sample(root, args.id, identifier, payload, origin, details)
        result["bundle"] = str(bundle)
        if context:
            _, task_id, attempt = context
            arguments = {
                "source": args.id,
                "identifier": identifier,
                "params": _redacted(_parse_params(args.param)),
            }
            outputs = tasks.file_records(root, [bundle / "artifact"])
            tasks.record(root, task_id, attempt, "source", outputs=outputs, arguments=arguments)
    return result


def _redacted(params: dict[str, str]) -> dict[str, str]:
    return {
        name: REDACTED if SECRET_PARAMETER.search(name) else value for name, value in params.items()
    }


def _identifier(args: argparse.Namespace, source: sources.Source) -> str:
    # Query strings may carry signed keys, so a URL is recorded by its path alone.
    if args.url:
        return urlsplit(args.url).path
    if args.param:
        query = _redacted(_parse_params(args.param))
        return "&".join(f"{name}={value}" for name, value in sorted(query.items()))
    return args.file or source.entry["example"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mk", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    simple = {
        "init": (handle_init, "create the storage folders"),
        "catalog": (handle_catalog, "list the data sources, engines and model repositories"),
        "settings": (handle_settings, "where each setting is set (environment or .env)"),
        "inventory": (handle_inventory, "engines installed on this computer"),
        "remote-inventory": (handle_remote_inventory, "engines found on the cluster"),
    }
    for name, (handler, summary) in simple.items():
        commands.add_parser(name, help=summary).set_defaults(handler=handler)
    commands.add_parser(
        "source-report", help="probe every public source, save small samples, write a report"
    ).set_defaults(handler=None)
    commands.add_parser(
        "fetch-pinned", aliases=["stock"], help="download the pinned input files, checksum-checked"
    ).set_defaults(handler=handle_fetch_pinned)
    _add_models_parser(commands)
    _add_task_parsers(commands)
    live = commands.add_parser(
        "watch", help="serve a live page of the tasks on this computer; view only"
    )
    live.add_argument("--port", type=int, default=watch.DEFAULT_PORT)
    live.set_defaults(handler=handle_watch)
    check = commands.add_parser(
        "check", help="check the install, local engines and scheduler; --online probes sources"
    )
    check.add_argument("--online", action="store_true")
    check.set_defaults(handler=handle_check)
    _add_source_parser(commands)
    _add_engine_parsers(commands)
    scheduler = commands.add_parser(
        "scheduler", help="the scheduler's queues, or one job, read only"
    )
    scheduler.add_argument("--job-id")
    scheduler.set_defaults(handler=handle_scheduler)
    _add_cooking_parsers(commands)
    return parser


def _add_cooking_parsers(commands: argparse._SubParsersAction) -> None:
    submit = commands.add_parser(
        "submit",
        help="send an attempt to the cluster and run its job script (owner sets the allowance)",
    )
    submit.add_argument("task")
    submit.add_argument("script", type=Path, help="job script inside the attempt's inputs")
    submit.add_argument("--potcar-set", help="POTCAR library set, e.g. potpaw_PBE")
    commands.add_parser(
        "queues", help="free nodes, cores, waiting jobs and run limit of each open queue"
    ).set_defaults(handler=handle_queues)
    preview = commands.add_parser(
        "preview", help="what a job script asks for next to its queue's free capacity; no changes"
    )
    preview.add_argument("task")
    preview.add_argument("script", type=Path)
    collect = commands.add_parser("collect", help="copy named files back from the run folder")
    collect.add_argument("task")
    collect.add_argument(
        "files",
        nargs="+",
        help="paths inside the run folder, e.g. vasp/OUTCAR, or a quoted pattern, 'eos-*/OUTCAR'",
    )
    remote_read = commands.add_parser(
        "remote-read",
        help="run grep, tail, head, wc or ls in the run folder, on record",
        usage="mk remote-read TASK [--attempt N] -- COMMAND [ARG ...]",
    )
    remote_read.add_argument("task")
    remote_read.add_argument(
        "remote_command",
        nargs="+",
        metavar="COMMAND",
        help="after --, e.g. -- grep -c 'General timing' vasp/OUTCAR",
    )
    potcar_info = commands.add_parser(
        "potcar-info", help="a library POTCAR's TITEL and ENMAX lines, on record; nothing else"
    )
    potcar_info.add_argument("task")
    potcar_info.add_argument("potcar_set", help="library set, e.g. potpaw_PBE")
    potcar_info.add_argument("elements", nargs="+", help="POTCAR names, e.g. Si O_h")
    tool_run = commands.add_parser(
        "tool-run", help="run a helper tool the owner listed (vaspkit) on task files, on record"
    )
    tool_run.add_argument("task")
    tool_run.add_argument("tool", help="a tool listed as REMOTE_TOOL_<NAME>, e.g. vaspkit")
    tool_run.add_argument("files", nargs="+", type=Path, help="task files the tool reads")
    tool_run.add_argument(
        "--input", action="append", default=[], help="one line of the tool's stdin, e.g. 303"
    )
    tool_run.set_defaults(handler=handle_tool_run)
    status = commands.add_parser("status", help="scheduler state of the attempt's job")
    status.add_argument("task")
    status.add_argument(
        "--wait", type=int, metavar="MINUTES", help="ask again until the job ends, up to MINUTES"
    )
    cancel = commands.add_parser("cancel", help="kill the attempt's job (within the allowance)")
    cancel.add_argument("task")
    handlers = {
        submit: handle_submit,
        preview: handle_preview,
        collect: handle_collect,
        remote_read: handle_remote_read,
        potcar_info: handle_potcar_info,
        status: handle_status,
        cancel: handle_cancel,
    }
    for parser, handler in handlers.items():
        parser.add_argument("--attempt", type=int, help="attempt (default: the latest)")
        parser.set_defaults(handler=handler)


def _add_models_parser(commands: argparse._SubParsersAction) -> None:
    models = commands.add_parser(
        "models", help="browse repository metadata; never download weights or run inference"
    )
    models.set_defaults(handler=handle_models)
    model_commands = models.add_subparsers(dest="model_command", required=True)
    model_commands.add_parser("repos", help="the model repositories MK knows")
    browse = model_commands.add_parser("browse", help="list a repository's releases or files")
    browse.add_argument("repository", choices=MODEL_REPOSITORIES)
    browse.add_argument("--page", type=int, default=1)
    browse.add_argument("--limit", type=int, default=5)
    browse.add_argument("--path", default="")
    browse.add_argument("--ref", default="HEAD")
    plan = model_commands.add_parser(
        "plan", help="pin one release asset or file to download later; downloads nothing"
    )
    plan.add_argument("repository", choices=MODEL_REPOSITORIES)
    plan.add_argument("--tag")
    plan.add_argument("--asset")
    plan.add_argument("--path")
    plan.add_argument("--ref", default="HEAD")
    plan.add_argument("--save", action="store_true")
    _add_task_options(plan)


def _add_task_parsers(commands: argparse._SubParsersAction) -> None:
    task_commands = commands.add_parser(
        "task", help="create, list, show or drop a task"
    ).add_subparsers(dest="task_command", required=True)
    new = task_commands.add_parser("new", help="create a task with attempt 1")
    new.add_argument("id")
    new.add_argument("--goal", default="")
    new.set_defaults(handler=handle_task_new)
    listing = task_commands.add_parser(
        "list", help="the latest verdict and cost of the named tasks, or of every task"
    )
    listing.add_argument("ids", nargs="*", metavar="ID")
    listing.set_defaults(handler=handle_task_list)
    show = task_commands.add_parser("show", help="summarize the goal and every attempt")
    show.add_argument("id")
    show.set_defaults(handler=handle_task_show)
    drop = task_commands.add_parser(
        "drop", help="mark a task the owner stopped, with the reason; nothing is deleted"
    )
    drop.add_argument("id")
    drop.add_argument("--reason", required=True, help="why the owner stopped it")
    drop.set_defaults(handler=handle_task_drop)
    attempt_commands = commands.add_parser(
        "attempt", help="recook, record files, estimates, results and verdicts of attempts"
    ).add_subparsers(dest="attempt_command", required=True)
    attempt = attempt_commands.add_parser("new", help="recook: derive a new attempt")
    attempt.add_argument("task")
    attempt.add_argument("--change", required=True, help="what differs from the parent attempt")
    attempt.add_argument("--reason", required=True, help="why the change was made")
    attempt.add_argument(
        "--from", dest="from_attempt", type=int, help="parent attempt (default: the latest)"
    )
    attempt.add_argument(
        "--empty", action="store_true", help="start with empty inputs instead of the parent's"
    )
    attempt.add_argument(
        "--use",
        action="append",
        default=[],
        metavar="INPUT=OUTPUT",
        help="put a parent output into the inputs, e.g. vasp/POSCAR=vasp/CONTCAR",
    )
    attempt.add_argument(
        "--use-remote",
        action="append",
        default=[],
        metavar="INPUT=OUTPUT",
        help="at submit, copy a parent output on the cluster, e.g. vasp/CHGCAR=vasp/CHGCAR",
    )
    attempt.set_defaults(handler=handle_attempt_new)
    correct = attempt_commands.add_parser(
        "correct", help="fix an attempt's change or reason; the earlier text is kept"
    )
    correct.add_argument("task")
    correct.add_argument("--attempt", type=int, help="attempt to correct (default: latest)")
    correct.add_argument("--change")
    correct.add_argument("--reason")
    correct.set_defaults(handler=handle_attempt_correct)
    _add_estimate_parser(attempt_commands)
    result = attempt_commands.add_parser(
        "result", help="record key numbers, checks, plots and method from a JSON file you wrote"
    )
    result.add_argument("task")
    result.add_argument("file", type=Path, help="JSON file in the task (see docs/COMMANDS.md)")
    result.add_argument("--attempt", type=int, help="attempt it belongs to (default: latest)")
    result.set_defaults(handler=handle_attempt_result)
    outcome = attempt_commands.add_parser(
        "outcome", help="record your verdict on an attempt against the plan's criteria"
    )
    outcome.add_argument("task")
    outcome.add_argument("verdict", choices=attempts.VERDICTS)
    outcome.add_argument("--note", required=True, help="which criteria passed or failed, briefly")
    outcome.add_argument("--attempt", type=int, help="attempt to judge (default: latest)")
    outcome.set_defaults(handler=handle_attempt_outcome)
    compare = attempt_commands.add_parser(
        "compare", help="what differs between two attempts' inputs and outputs"
    )
    compare.add_argument("task")
    compare.add_argument("first", type=int)
    compare.add_argument("second", type=int)
    compare.set_defaults(handler=handle_attempt_compare)
    record = attempt_commands.add_parser(
        "record", help="log files you wrote in the task (inputs, scripts) with their checksums"
    )
    record.add_argument("task")
    record.add_argument("paths", nargs="+", type=Path, help="files or folders inside the task")
    record.add_argument("--attempt", type=int, help="attempt to record against (default: latest)")
    record.add_argument(
        "--from-task",
        metavar="OTHER",
        help="record files of another task that this one reads, e.g. a reference result",
    )
    record.add_argument(
        "--derived-from",
        type=Path,
        action="append",
        default=[],
        metavar="BUNDLE",
        help="saved bundle the files were made from (repeat for several); checked, then linked",
    )
    record.add_argument(
        "--record",
        action="append",
        default=[],
        metavar="ID[,ID...]",
        help="Materials Project records of those bundles the files hold, e.g. mp-72,mp-134",
    )
    record.set_defaults(handler=handle_attempt_record)
    add = attempt_commands.add_parser(
        "add", help="copy a saved source file (a potential, a model file) into the inputs"
    )
    add.add_argument("task")
    add.add_argument("bundle", type=Path, help="saved source bundle (its folder)")
    add.add_argument("name", help="path inside the attempt's inputs, e.g. lammps/Cu.eam.alloy")
    add.add_argument("--attempt", type=int, help="attempt to add to (default: latest)")
    add.set_defaults(handler=handle_attempt_add)


def _add_estimate_parser(attempt_commands: argparse._SubParsersAction) -> None:
    estimate = attempt_commands.add_parser(
        "estimate", help="record what you expect of a job before it runs: time, basis and result"
    )
    estimate.add_argument("task")
    estimate.add_argument("--minutes", type=float, required=True, help="expected run time")
    estimate.add_argument("--basis", required=True, help="what the time rests on, or 'unverified'")
    estimate.add_argument("--expect", required=True, help="the result you expect, with units")
    estimate.add_argument("--steps", type=int, help="how many steps or runs the job has in total")
    estimate.add_argument(
        "--progress",
        metavar="COMMAND",
        help="a read whose output lines start with the number of steps done, "
        "e.g. \"grep -rch --include=OUTCAR 'General timing' vasp\"",
    )
    estimate.add_argument("--attempt", type=int, help="attempt to estimate (default: latest)")
    estimate.set_defaults(handler=handle_attempt_estimate)


def _add_task_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--task", help="record this action in the task's ledger")
    parser.add_argument("--attempt", type=int, help="attempt to record against (default: latest)")


def _add_source_parser(commands: argparse._SubParsersAction) -> None:
    source = commands.add_parser(
        "source", help="probe a data source, or fetch and --save a bounded query from it"
    )
    source.add_argument("id", choices=sources.CATALOG)
    source.add_argument("--url")
    source.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")
    source.add_argument("--file", help="read a selected file from a configured local source")
    source.add_argument("--save", action="store_true")
    _add_task_options(source)
    source.set_defaults(handler=handle_source)


def _add_engine_parsers(commands: argparse._SubParsersAction) -> None:
    prepare = commands.add_parser(
        "prepare", help="write an engine's input structure from a structure file or saved bundle"
    )
    prepare.add_argument("engine", choices=engines.PREPARE_TARGETS)
    prepare.add_argument("file", type=Path, help="a structure file, or a saved bundle's folder")
    prepare.add_argument("output", type=Path, nargs="?", help="omit when using --task")
    prepare.add_argument("--record", help="which record of a Materials Project bundle, e.g. mp-149")
    prepare.add_argument("--format", help="ASE format name, when it can't be told from the file")
    prepare.add_argument(
        "--derived-from",
        type=Path,
        metavar="BUNDLE",
        help="saved source bundle the structure file was extracted from",
    )
    prepare.add_argument(
        "--replace",
        action="store_true",
        help="rewrite the structure in inputs already prepared, keeping the other files",
    )
    _add_task_options(prepare)
    prepare.set_defaults(handler=handle_prepare)
    inspect = commands.add_parser(
        "inspect-output", help="look for an engine's completion marker in its output file"
    )
    inspect.add_argument("engine", choices=engines.INPUTS)
    inspect.add_argument("file", type=Path)
    _add_task_options(inspect)
    inspect.set_defaults(handler=handle_inspect_output)
    nep = commands.add_parser("inspect-nep", help="read a NEP model file's header")
    nep.add_argument("file", type=Path)
    _add_task_options(nep)
    nep.set_defaults(handler=handle_inspect_nep)


def _parse(parser: argparse.ArgumentParser, argv: list[str] | None) -> argparse.Namespace:
    """Parse the command line; prepare's output folder may also follow its options."""
    args, extra = parser.parse_known_args(argv)
    # argparse fills an optional positional before the options, then rejects it after them.
    if args.command == "prepare" and args.output is None and len(extra) == 1:
        if not extra[0].startswith("-"):
            args.output, extra = Path(extra[0]), []
    if extra:
        parser.error(f"unrecognized arguments: {' '.join(extra)}")
    return args


def _error(message: str) -> str:
    """An error as JSON, like every other answer; it goes to stderr with exit code 2."""
    return json.dumps({"status": "error", "error": message}, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = _parse(parser, argv)
    if args.command == "source-report":
        from materials_kitchen import source_report

        return source_report.main()
    try:
        result = args.handler(args)
    except ModuleNotFoundError as exc:
        if (exc.name or "").startswith(PACKAGE_NAME):
            raise
        parser.exit(USAGE_ERROR, _error(f"{exc.name} is not installed; {FULL_EXTRA_HINT}"))
    except (sources.Pending, ValueError, OSError, checks.LocalCheckFailed) as exc:
        parser.exit(USAGE_ERROR, _error(str(exc)))
    print(json.dumps(result, indent=2))
    return int(result.get("status") in UNREADY_STATUSES)
