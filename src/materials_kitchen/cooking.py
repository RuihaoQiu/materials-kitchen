"""Cooking on the cluster: submit an attempt, watch it, read or collect its outputs, or cancel it.

The chef writes the job script and chooses every setting in it; the owner decides, job by job,
which queue and how much time to spend, after seeing what is free (`queues`, `preview`). The
kitchen reads the request from the script, moves files, and records each step in the ledger.
"""

import hashlib
import json
import re
import shlex
import shutil
import time
from pathlib import Path
from typing import Any

from materials_kitchen import compute, config, estimates, tasks
from materials_kitchen.remote_reads import check_read

JOB_SUBMITTED = re.compile(r"Job <([0-9]+)> is submitted")
RELATIVE_PATH = re.compile(r"[A-Za-z0-9_+-][A-Za-z0-9_.+-]*(?:/[A-Za-z0-9_+-][A-Za-z0-9_.+-]*)*")
# LSF writes a job's run time as "143 second(s)".
RUN_SECONDS = re.compile(r"\s*([0-9]+)")
WALL_TIME = re.compile(r"(?:([0-9]+):)?([0-9]+)")
REQUIRED_OPTIONS = ("-q", "-n", "-W")
POTCAR_SPEC = "POTCAR.spec"
# LSF states of a job that has not ended; its outputs are not ready to reuse.
RUNNING_JOB = "RUN"
UNFINISHED_JOB = ("PEND", "RUN", "PSUSP", "USUSP", "SSUSP")
# Left by a compile check or Finder; never inputs, so submit removes them before copying.
CACHE_FOLDERS = ("__pycache__",)
CACHE_FILES = (".DS_Store", "*.pyc")
MINUTES_PER_HOUR = 60
SECONDS_PER_MINUTE = 60
# How often `mk status --wait` asks the scheduler again.
WAIT_POLL_SECONDS = 30
# A collect pattern: a plain relative path whose parts may hold * (expanded in the run folder).
COLLECT_PATTERN = re.compile(
    r"[A-Za-z0-9_*+-][A-Za-z0-9_.*+-]*(?:/[A-Za-z0-9_*+-][A-Za-z0-9_.*+-]*)*"
)
SECONDS_PER_HOUR = 3600
# LSF ends each job report (the -o file) with a resource usage summary; MK keeps these lines.
LSF_SUMMARY = "Resource usage summary:"
LSF_SECONDS = {
    "run_seconds": re.compile(r"^\s*Run time\s*:\s*([0-9.]+) sec\."),
    "cpu_seconds": re.compile(r"^\s*CPU time\s*:\s*([0-9.]+) sec\."),
    "turnaround_seconds": re.compile(r"^\s*Turnaround time\s*:\s*([0-9.]+) sec\."),
}
LSF_MAX_MEMORY = re.compile(r"^\s*Max Memory\s*:\s*([0-9.]+ \w+)")
# One line per open queue: name|nodes|cores per node|idle nodes|free cores|pending jobs|run limit
QUEUE_CAPACITY = r"""
for q in $(bqueues -u $USER -o 'queue_name status' -noheader | awk '$2 ~ /^Open/ {print $1}'); do
  hosts=$(bqueues -l $q | awk '/^HOSTS:/ {$1=""; print}' | tr -d /)
  limit=$(bqueues -l $q | awk '/RUNLIMIT/ {getline; print $1; exit}')
  pending=$(bqueues -o pend -noheader $q)
  bhosts -w $hosts 2>/dev/null | awk -v q=$q -v limit="$limit" -v pending="$pending" '
    NR > 1 && $2 !~ /unavail|Adm/ {n++; per=$4; f=$4-$5; if (f > 0) free+=f; if ($5 == 0) idle++}
    END {printf "%s|%d|%d|%d|%d|%d|%s\n", q, n, per, idle, free, pending, limit}'
done
"""


def submit(
    root: Path, task_id: str, attempt: int, script: Path, potcar_set: str | None
) -> dict[str, Any]:
    """Send an attempt's inputs to its own run folder, build POTCARs there, and run bsub."""
    _require_lsf()
    inputs = (tasks.attempt_folder(root, task_id, attempt) / "inputs").resolve()
    script = _job_script(root, task_id, attempt, script)
    if _submission(root, task_id, attempt):
        raise ValueError(f"attempt {attempt} was already submitted; recook with `mk attempt new`")
    request = job_request(script)
    specs = sorted(inputs.rglob(POTCAR_SPEC))
    if specs and not potcar_set:
        raise ValueError("the inputs have a POTCAR.spec; choose the library set with --potcar-set")
    uses = _remote_uses(root, task_id, attempt, inputs)
    host, run_dir = cluster_host(), run_folder(task_id, attempt)
    removed = _remove_caches(inputs)
    compute.remote_run(host, f"mkdir -p {run_dir.rsplit('/', 1)[0]} && mkdir {run_dir}")
    potcars, remote_inputs = _stock_run_folder(host, run_dir, inputs, specs, potcar_set, uses)
    script_dir = _relative(script.parent, inputs)
    output = compute.remote_run(host, f"cd {run_dir}/{script_dir} && bsub < {script.name}")
    submitted = JOB_SUBMITTED.search(output)
    if not submitted:
        raise ValueError(f"bsub did not report a job ID: {output.strip()[:200]}")
    result = {"job_id": submitted[1], "remote_dir": run_dir, "potcars": potcars}
    if remote_inputs:
        result["remote_inputs"] = remote_inputs
    if removed:
        result["removed_caches"] = removed
    arguments = {"script": _relative(script, inputs), "potcar_set": potcar_set} | request
    files = tasks.file_records(root, [inputs])
    tasks.record(root, task_id, attempt, "submit", inputs=files, arguments=arguments, result=result)
    return {"task": task_id, "attempt": attempt} | request | result


def status(
    root: Path, task_id: str, attempt: int, wait_minutes: int | None = None
) -> dict[str, Any]:
    """The scheduler's view of the attempt's job; with a wait, ask again until the job ends.

    While waiting, a scheduler read that fails (a slow `bjobs`) is asked again at the next poll.
    """
    job_id = _job_id(root, task_id, attempt)
    if wait_minutes is None:
        checked = _job_state(job_id)
        _keep_status(root, task_id, attempt, checked)
        return checked
    checked = _read_job_state(job_id)
    _keep_status(root, task_id, attempt, checked)
    for _ in range(wait_minutes * SECONDS_PER_MINUTE // WAIT_POLL_SECONDS):
        if _has_ended(checked):
            break
        time.sleep(WAIT_POLL_SECONDS)
        checked = _read_job_state(job_id)
        _keep_status(root, task_id, attempt, checked)
    return checked | {"ended": _has_ended(checked)}


def _keep_status(root: Path, task_id: str, attempt: int, checked: dict[str, Any]) -> None:
    """Leave the job's state, run time and progress where the live page finds them."""
    if checked.get("status") == "failed":
        return
    done = None
    if checked["state"] == RUNNING_JOB:
        done = _count_progress(root, task_id, attempt)
    seconds = checked["run_seconds"]
    known = {"state": checked["state"], "run_seconds": seconds, "done": done}
    estimates.save_status(root, task_id, attempt, known)


def _count_progress(root: Path, task_id: str, attempt: int) -> int | None:
    """Run the progress command the chef saved with the estimate, if there is one."""
    estimate = estimates.latest_estimate(root, task_id, attempt)
    if not estimate or not estimate["progress"]:
        return None
    command = shlex.join(shlex.split(estimate["progress"]))
    line = f"cd {run_folder(task_id, attempt)} && {command}"
    try:
        return estimates.count_done(compute.remote_result(cluster_host(), line).stdout)
    except ValueError:  # ssh failed; the job's state is still worth keeping
        return None


def _has_ended(checked: dict[str, Any]) -> bool:
    return checked.get("status") != "failed" and checked["state"] not in UNFINISHED_JOB


def _job_state(job_id: str) -> dict[str, Any]:
    checked = _read_job_state(job_id)
    if checked.get("status") == "failed":
        raise ValueError(f"could not read the state of job {job_id}: {checked.get('reason')}")
    return checked


def _read_job_state(job_id: str) -> dict[str, Any]:
    """The scheduler's answer, with its "id|STATE|seconds" row taken apart."""
    checked = compute.scheduler_check(job_id)
    rows = checked.get("rows") or []
    _, state, run_time = rows[0].split("|") if rows else (None, None, "")
    seconds = RUN_SECONDS.match(run_time)
    parts = {"state": state, "run_seconds": int(seconds[1]) if seconds else None}
    return {"job_id": job_id} | parts | checked


def cancel(root: Path, task_id: str, attempt: int) -> dict[str, Any]:
    _require_lsf()
    job_id = _job_id(root, task_id, attempt)
    message = compute.remote_run(cluster_host(), f"bkill {job_id}").strip()
    result = {"job_id": job_id, "message": message}
    tasks.record(root, task_id, attempt, "cancel", result=result)
    return {"task": task_id, "attempt": attempt} | result


def collect(root: Path, task_id: str, attempt: int, names: list[str]) -> dict[str, Any]:
    """Copy the named files from the attempt's run folder into its outputs folder."""
    _job_id(root, task_id, attempt)
    for name in names:
        if not COLLECT_PATTERN.fullmatch(name) or ".." in name.split("/"):
            raise ValueError(f"{name!r} must be a plain path inside the run folder")
    host, run_dir = cluster_host(), run_folder(task_id, attempt)
    names = [found for name in names for found in _expand(host, run_dir, name)]
    outputs = tasks.attempt_folder(root, task_id, attempt) / "outputs"
    collected = []
    for name in names:
        local = outputs / name
        local.parent.mkdir(parents=True, exist_ok=True)
        compute.copy_from(host, f"{run_dir}/{name}", local)
        collected.append(local)
    files = tasks.file_records(root, collected)
    tasks.record(root, task_id, attempt, "collect", outputs=files, arguments={"files": names})
    result = {"task": task_id, "attempt": attempt, "collected": files}
    for path in collected:
        if used := _record_usage(root, task_id, attempt, path):
            result["usage"] = used
    return result


def read_run_folder(root: Path, task_id: str, attempt: int, command: list[str]) -> dict[str, Any]:
    """Run one read-only command in the attempt's run folder; record it with its output checksum."""
    check_read(command)
    _job_id(root, task_id, attempt)
    line = f"cd {run_folder(task_id, attempt)} && {shlex.join(command)}"
    done = compute.remote_result(cluster_host(), line)
    result = {
        "exit": done.returncode,
        "lines": len(done.stdout.splitlines()),
        "sha256": hashlib.sha256(done.stdout.encode()).hexdigest(),
    }
    if done.stderr:
        result["error"] = done.stderr[: compute.REASON_LIMIT].strip()
    arguments = {"command": command}
    tasks.record(root, task_id, attempt, "remote-read", arguments=arguments, result=result)
    return (
        {"task": task_id, "attempt": attempt, "command": command} | result | {"output": done.stdout}
    )


def _expand(host: str, run_dir: str, name: str) -> list[str]:
    """A name as it is, or the run folder's files matching a pattern such as eos-*/OUTCAR."""
    if "*" not in name:
        return [name]
    found = compute.remote_run(host, f"cd {run_dir} && ls -d {name}").split()
    for path in found:
        if not RELATIVE_PATH.fullmatch(path):
            raise ValueError(f"{path!r} matched {name!r} but is not a plain path")
    return found


def _record_usage(root: Path, task_id: str, attempt: int, path: Path) -> dict[str, Any] | None:
    """Log what the job used, next to what it asked for, if the file is LSF's job report."""
    report = _lsf_usage(path)
    if not report or "run_seconds" not in report:
        return None
    request = _submission(root, task_id, attempt)["arguments"]
    hours = report["run_seconds"] / SECONDS_PER_HOUR
    used = report | {
        "cores": request["cores"],
        "core_hours_used": round(request["cores"] * hours, 3),
        "core_hours_requested": request["core_hours"],
        "wall_minutes_requested": request["wall_minutes"],
    }
    inputs = tasks.file_records(root, [path])
    tasks.record(root, task_id, attempt, "usage", inputs=inputs, result=used)
    return used


def _lsf_usage(path: Path) -> dict[str, Any]:
    """Read the usage lines after LSF's summary header, line by line, however long the file."""
    found: dict[str, Any] = {}
    in_summary = False
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            in_summary = in_summary or line.strip() == LSF_SUMMARY
            if not in_summary:
                continue
            for key, pattern in LSF_SECONDS.items():
                if match := pattern.match(line):
                    found[key] = float(match[1])
            if match := LSF_MAX_MEMORY.match(line):
                found["max_memory"] = match[1]
    return found


def job_request(script: Path) -> dict[str, Any]:
    """Read the queue, cores and wall time a job script asks for from its #BSUB lines."""
    options: dict[str, str] = {}
    for line in script.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#BSUB"):
            continue
        words = shlex.split(line.removeprefix("#BSUB"), comments=True)
        if words and words[0] in REQUIRED_OPTIONS:
            if words[0] in options or len(words) < 2:
                raise ValueError(f"{script.name}: give #BSUB {words[0]} exactly once, with a value")
            options[words[0]] = words[1]
    missing = [option for option in REQUIRED_OPTIONS if option not in options]
    if missing:
        raise ValueError(f"{script.name} must set #BSUB {' '.join(missing)}")
    wall = WALL_TIME.fullmatch(options["-W"])
    if not options["-n"].isdigit() or not wall:
        raise ValueError(f"{script.name}: -n must be a core count and -W [hours:]minutes")
    minutes = int(wall[1] or 0) * MINUTES_PER_HOUR + int(wall[2])
    cores = int(options["-n"])
    return {
        "queue": options["-q"],
        "cores": cores,
        "wall_minutes": minutes,
        "core_hours": round(cores * minutes / MINUTES_PER_HOUR, 2),
    }


def queues() -> list[dict[str, Any]]:
    """Free capacity right now in every LSF queue open to this account."""
    _require_lsf()
    rows = []
    for line in compute.remote_run(cluster_host(), QUEUE_CAPACITY).splitlines():
        name, *numbers, limit = line.split("|")
        nodes, per_node, idle, free, pending = map(int, numbers)
        rows.append(
            {
                "queue": name,
                "nodes": nodes,
                "cores_per_node": per_node,
                "idle_nodes": idle,
                "free_cores": free,
                "pending_jobs": pending,
                "run_limit_hours": round(float(limit) / MINUTES_PER_HOUR, 1) if limit else None,
            }
        )
    return rows


def preview(root: Path, task_id: str, attempt: int, script: Path) -> dict[str, Any]:
    """What a job script asks for, next to what its queue has free now. Sends nothing.

    Every queue's free capacity goes into the ledger, as what the chef could choose from.
    """
    request = job_request(_job_script(root, task_id, attempt, script))
    seen = queues()
    row = next((row for row in seen if row["queue"] == request["queue"]), None)
    warnings = []
    if row is None:
        warnings.append(f"queue {request['queue']} is not open to this account")
    elif row["run_limit_hours"] and request["wall_minutes"] > row["run_limit_hours"] * 60:
        warnings.append(f"wall time is over the queue's run limit of {row['run_limit_hours']} h")
    elif request["cores"] > row["free_cores"]:
        warnings.append("fewer cores are free than requested now, so the job will wait")
    estimate = estimates.latest_estimate(root, task_id, attempt)
    if estimate is None:
        warnings.append("no estimate on record; save yours with `mk attempt estimate`")
    elif estimate["minutes"] > request["wall_minutes"]:
        warnings.append(f"wall time is under your estimate of {estimate['minutes']:g} min")
    result = {"queues": seen, "warnings": warnings}
    tasks.record(root, task_id, attempt, "preview", arguments=request, result=result)
    used = sum(
        entry["result"]["core_hours_used"]
        for entry in tasks.ledger_entries(root, task_id)
        if entry["action"] == "usage"
    )
    return request | {"queue_now": row, "warnings": warnings, "task_core_hours_used": used}


def run_folder(task_id: str, attempt: int) -> str:
    root = compute.remote_root()
    if not root:
        raise ValueError("set MATERIALS_REMOTE_ROOT to the remote folder that holds runs/")
    return f"{root}/runs/{task_id}/attempt-{attempt}"


def _remove_caches(inputs: Path) -> list[str]:
    folders = [path for name in CACHE_FOLDERS for path in inputs.rglob(name) if path.is_dir()]
    files = [path for name in CACHE_FILES for path in inputs.rglob(name) if path.is_file()]
    for folder in folders:
        shutil.rmtree(folder)
    for file in files:
        file.unlink(missing_ok=True)  # a .pyc may have gone with its __pycache__ folder
    return sorted(path.relative_to(inputs).as_posix() for path in [*folders, *files])


def _stock_run_folder(
    host: str,
    run_dir: str,
    inputs: Path,
    specs: list[Path],
    potcar_set: str | None,
    uses: list[tuple[str, dict[str, Any]]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Copy the inputs, build POTCARs and copy reused parent outputs on the cluster.

    On failure remove the new run folder so a retry can start.
    """
    try:
        compute.copy_to(host, sorted(inputs.iterdir()), run_dir)
        potcars = [_assemble_potcar(host, run_dir, inputs, spec, potcar_set) for spec in specs]
        return potcars, [_copy_parent_output(host, run_dir, *use) for use in uses]
    except ValueError:
        compute.remote_run(host, f"rm -r {run_dir}")
        raise


def _remote_uses(
    root: Path, task_id: str, attempt: int, inputs: Path
) -> list[tuple[str, dict[str, Any]]]:
    """Each parent output the attempt takes on the cluster, with its path there.

    Refused while a parent's job has not ended, or when the inputs hold a file of the same name.
    """
    record = tasks.attempt_folder(root, task_id, attempt) / tasks.ATTEMPT_RECORD
    uses = json.loads(record.read_text(encoding="utf-8")).get("remote_uses", [])
    for use in uses:
        if not RELATIVE_PATH.fullmatch(use["input"]) or not RELATIVE_PATH.fullmatch(use["output"]):
            raise ValueError(f"{use} must name plain paths inside the run folders")
        if (inputs / use["input"]).exists():
            raise ValueError(f"the inputs already hold {use['input']}, which --use-remote fills")
        parent = use["from_attempt"]
        if status(root, task_id, parent)["state"] in UNFINISHED_JOB:
            raise ValueError(f"attempt {parent}'s job has not ended; its outputs are not ready")
    return [
        (
            f"{run_folder(task_id, use['from_attempt'])}/{use['output']}",
            _with_origin(root, task_id, use),
        )
        for use in uses
    ]


def _with_origin(root: Path, task_id: str, use: dict[str, Any]) -> dict[str, Any]:
    """Name the attempt that made the file, when the parent had itself taken it remotely."""
    parent = _submission(root, task_id, use["from_attempt"]) or {}
    taken = (parent.get("result") or {}).get("remote_inputs", [])
    source = next((item for item in taken if item["input"] == use["output"]), None)
    if source is None:
        return use
    return use | {"origin_attempt": source.get("origin_attempt", source["from_attempt"])}


def _copy_parent_output(
    host: str, run_dir: str, source: str, use: dict[str, Any]
) -> dict[str, Any]:
    copy = f"cp {source} {run_dir}/{use['input']}"
    output = compute.remote_run(host, f"cd {run_dir} && {copy} && sha256sum {use['input']}")
    return use | {"sha256": output.split()[0]}


def _assemble_potcar(
    host: str, run_dir: str, inputs: Path, spec: Path, potcar_set: str
) -> dict[str, Any]:
    """Concatenate the library POTCARs named in a spec, in its order, next to the spec."""
    elements = [line.strip() for line in spec.read_text(encoding="utf-8").splitlines()]
    elements = [element for element in elements if element]
    for name in [potcar_set, *elements]:
        if not RELATIVE_PATH.fullmatch(name) or "/" in name:
            raise ValueError(f"{name!r} is not a plain POTCAR set or element name")
    library = f"{compute.remote_root()}/{compute.POTCAR_LIBRARY}/{potcar_set}"
    sources = " ".join(f"{library}/{element}/POTCAR" for element in elements)
    folder = _relative(spec.parent, inputs)
    line = f"cd {run_dir}/{folder} && cat {sources} > POTCAR && grep -h TITEL POTCAR"
    output = compute.remote_run(host, f"{line} && sha256sum POTCAR").splitlines()
    titels = [entry.strip() for entry in output if "TITEL" in entry]
    if len(titels) != len(elements):
        raise ValueError(f"POTCAR in {folder} has {len(titels)} TITEL lines for {elements}")
    return {
        "folder": folder,
        "elements": elements,
        "titel": titels,
        "sha256": output[-1].split()[0],
    }


def _job_script(root: Path, task_id: str, attempt: int, script: Path) -> Path:
    inputs = (tasks.attempt_folder(root, task_id, attempt) / "inputs").resolve()
    script = script.resolve()
    if not script.is_file() or not script.is_relative_to(inputs):
        raise ValueError(f"the job script must be a file in attempt {attempt}'s inputs folder")
    return script


def _relative(path: Path, inputs: Path) -> str:
    relative = path.relative_to(inputs).as_posix()
    if relative != "." and not RELATIVE_PATH.fullmatch(relative):
        raise ValueError(f"{relative!r} must use only letters, digits and . _ + -")
    return relative


def _submission(root: Path, task_id: str, attempt: int) -> dict[str, Any] | None:
    entries = tasks.ledger_entries(root, task_id)
    submits = [e for e in entries if e["action"] == "submit" and e["attempt"] == attempt]
    return submits[-1] if submits else None


def _job_id(root: Path, task_id: str, attempt: int) -> str:
    submission = _submission(root, task_id, attempt)
    if not submission:
        raise ValueError(f"attempt {attempt} of {task_id} has not been submitted")
    return submission["result"]["job_id"]


def cluster_host() -> str:
    host = config.setting("MATERIALS_COMPUTE_SSH")
    if not host:
        raise ValueError("set MATERIALS_COMPUTE_SSH to the cluster's SSH alias")
    return host


def _require_lsf() -> None:
    if config.setting("MATERIALS_SCHEDULER") != "lsf":
        raise ValueError("submit and cancel support LSF only so far (MATERIALS_SCHEDULER=lsf)")
