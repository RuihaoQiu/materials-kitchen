"""Slurm's side of cooking: what a job script asks for, its partitions, states and use.

MK reads what Slurm says and makes no choice; the chef writes the script.
"""

import math
import re
import shlex
from pathlib import Path
from typing import Any

SUBMITTED = re.compile(r"Submitted batch job ([0-9]+)")
DIRECTIVE = "#SBATCH"
# Each option MK reads, by its long name; the short form maps to it.
SHORT_OPTIONS = {"-p": "--partition", "-n": "--ntasks", "-c": "--cpus-per-task", "-t": "--time"}
READ_OPTIONS = ("--partition", "--ntasks", "--cpus-per-task", "--time")
REQUIRED_OPTIONS = ("--partition", "--ntasks", "--time")
# These spread tasks over nodes; MK counts cores only from --ntasks, so that must be given too.
NODE_OPTIONS = ("--nodes", "-N", "--ntasks-per-node")
MINUTES_PER_HOUR = 60
MINUTES_PER_DAY = 1440
SECONDS_PER_MINUTE = 60
# sacct's states of a job that has not ended, and of one that ended without finishing its work.
RUNNING = "RUNNING"
UNFINISHED = (
    "PENDING",
    RUNNING,
    "SUSPENDED",
    "COMPLETING",
    "CONFIGURING",
    "REQUEUED",
    "RESIZING",
    "STAGE_OUT",
    "STOPPED",
)
ENDED_BADLY = (
    "FAILED",
    "TIMEOUT",
    "CANCELLED",
    "OUT_OF_MEMORY",
    "NODE_FAIL",
    "BOOT_FAIL",
    "DEADLINE",
    "PREEMPTED",
)
# One allocation line per job, fields split by "|": its state, then its run time in seconds.
JOB_COMMAND = ["sacct", "--noheader", "--parsable2", "--allocations"]
IDLE_MARK, PENDING_MARK = "MK-IDLE", "MK-PENDING"
# Partition|state|time limit|cores per node|nodes|cores allocated/idle/other/total, one line per
# group of like nodes; then the idle nodes per partition; then each pending job's partitions.
QUEUE_CAPACITY = (
    "sinfo --noheader --format='%P|%a|%l|%c|%D|%C'"
    f"; echo {IDLE_MARK}; sinfo --noheader --states=idle --format='%P|%D'"
    f"; echo {PENDING_MARK}; squeue --noheader --states=PENDING --format=%P"
)
NO_LIMIT = ("infinite", "UNLIMITED")


def job_request(script: Path) -> dict[str, Any]:
    """Read the partition, cores and wall time from the #SBATCH lines Slurm itself would read."""
    options = _directives(script)
    if "--ntasks" not in options and any(option in options for option in NODE_OPTIONS):
        raise ValueError(f"{script.name}: give #SBATCH --ntasks, so the cores can be counted")
    missing = [option for option in REQUIRED_OPTIONS if option not in options]
    if missing:
        raise ValueError(f"{script.name} must set #SBATCH {' '.join(missing)}")
    counts = (options["--ntasks"], options.get("--cpus-per-task", "1"))
    if not all(count.isdigit() for count in counts):
        raise ValueError(f"{script.name}: --ntasks and --cpus-per-task must be whole numbers")
    cores = int(counts[0]) * int(counts[1])
    minutes = wall_minutes(options["--time"])
    return {
        "queue": options["--partition"],
        "cores": cores,
        "wall_minutes": minutes,
        "core_hours": round(cores * minutes / MINUTES_PER_HOUR, 2),
    }


def _directives(script: Path) -> dict[str, str]:
    """The options MK reads, from the #SBATCH lines before the script's first command."""
    options: dict[str, str] = {}
    for line in script.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            break
        if not line.startswith(DIRECTIVE):
            continue
        words = shlex.split(line.removeprefix(DIRECTIVE), comments=True)
        for name, value in _options(words):
            if name in options:
                raise ValueError(f"{script.name}: give #SBATCH {name} exactly once")
            options[name] = value
    return options


def _options(words: list[str]) -> list[tuple[str, str]]:
    """Each option and its value, in the forms --name=value, --name value and -x value."""
    found, index = [], 0
    while index < len(words):
        name, _, value = words[index].partition("=")
        name = SHORT_OPTIONS.get(name, name)
        if not value and name.startswith("-") and index + 1 < len(words):
            if not words[index + 1].startswith("-"):
                index += 1
                value = words[index]
        if name in READ_OPTIONS or name in NODE_OPTIONS:
            found.append((name, value))
        index += 1
    return found


def wall_minutes(text: str) -> int:
    """Slurm's time forms in whole minutes: M, M:S, H:M:S, D-H, D-H:M and D-H:M:S."""
    days, _, clock = text.rpartition("-")
    parts = clock.split(":")
    if not all(part.isdigit() for part in parts) or (days and not days.isdigit()):
        raise ValueError(f"cannot read the time {text!r}; use for example 2:00:00 or 1-12:00")
    numbers = [int(part) for part in parts]
    if days and len(numbers) <= 3:
        hours, minutes, seconds = [*numbers, 0, 0][:3]
        total = int(days) * MINUTES_PER_DAY + hours * MINUTES_PER_HOUR + minutes
        return total + math.ceil(seconds / SECONDS_PER_MINUTE)
    forms = {1: (0, numbers[0], 0), 2: (0, *numbers), 3: tuple(numbers)}
    if len(numbers) not in forms:
        raise ValueError(f"cannot read the time {text!r}; use for example 2:00:00 or 1-12:00")
    hours, minutes, seconds = forms[len(numbers)]
    return hours * MINUTES_PER_HOUR + minutes + math.ceil(seconds / SECONDS_PER_MINUTE)


def queues(output: str) -> list[dict[str, Any]]:
    """One row per partition that is up, from the output of QUEUE_CAPACITY."""
    groups, idle_part, pending_part = _sections(output)
    rows: dict[str, dict[str, Any]] = {}
    for line in groups:
        name, state, limit, per_node, nodes, cores = line.split("|")
        if state != "up":
            continue
        row = rows.setdefault(name.rstrip("*"), _empty_row(name.rstrip("*"), limit))
        row["nodes"] += int(nodes)
        row["cores_per_node"] = max(row["cores_per_node"], int(per_node.rstrip("+")))
        row["free_cores"] += int(cores.split("/")[1])
    for line in idle_part:
        name, nodes = line.split("|")
        if name.rstrip("*") in rows:
            rows[name.rstrip("*")]["idle_nodes"] += int(nodes)
    for line in pending_part:
        for name in line.split(","):
            if name in rows:
                rows[name]["pending_jobs"] += 1
    return list(rows.values())


def _sections(output: str) -> tuple[list[str], list[str], list[str]]:
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    idle, pending = lines.index(IDLE_MARK), lines.index(PENDING_MARK)
    return lines[:idle], lines[idle + 1 : pending], lines[pending + 1 :]


def _empty_row(name: str, limit: str) -> dict[str, Any]:
    hours = None if limit in NO_LIMIT else round(wall_minutes(limit) / MINUTES_PER_HOUR, 1)
    return {
        "queue": name,
        "nodes": 0,
        "cores_per_node": 0,
        "idle_nodes": 0,
        "free_cores": 0,
        "pending_jobs": 0,
        "run_limit_hours": hours,
    }


def usage_command(job_id: str) -> str:
    return shlex.join([*JOB_COMMAND, "--format=State,ElapsedRaw", "--jobs", job_id])


def usage(output: str) -> dict[str, Any] | None:
    """The run time of an ended job from sacct's line, or None while it has not ended."""
    lines = output.splitlines()
    if not lines:
        return None
    state, seconds = lines[0].split("|")
    state = state.split()[0]
    if state in UNFINISHED or not seconds.isdigit():
        return None
    return {"state": state, "run_seconds": float(seconds)}
