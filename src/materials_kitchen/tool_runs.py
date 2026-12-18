"""Helper tools on the cluster (vaspkit and the like): one run in a folder of its own, on record.

The owner lists each tool a chef may start as `REMOTE_TOOL_<NAME>=/absolute/path`. A run copies
the chosen task files into a new folder under `runs/TASK/tools/`, gives the tool its input lines
on stdin, deletes any POTCAR it wrote (keeping only the TITEL lines), and brings every other new
or changed file back into the task's `code/tool-runs/` folder. The chef chooses what to run.
"""

import hashlib
import re
import shlex
from pathlib import Path
from typing import Any

from materials_kitchen import compute, config, cooking, tasks

TOOL_NAME = re.compile(r"[a-z][a-z0-9_]*")
TOOL_SETTING = "REMOTE_TOOL_{}"
# Seconds; a helper prepares inputs on the login node and never runs a calculation.
TOOL_TIMEOUT = 120
TOOL_RUNS = "tool-runs"
POTCAR = "POTCAR"
CHECKSUM_LINE = re.compile(r"([0-9a-f]{64})  \./(.+)")


def run(
    root: Path, task_id: str, tool: str, input_lines: list[str], paths: list[Path]
) -> dict[str, Any]:
    """Run a listed tool on copies of task files; record what went in and what came out."""
    executable = _tool_path(tool)
    inputs = _input_files(root, task_id, paths)
    host = cooking.cluster_host()
    local, remote = _new_folders(root, task_id, tool)
    compute.remote_run(host, f"mkdir -p {remote.rsplit('/', 1)[0]} && mkdir {remote}")
    compute.copy_to(host, inputs, remote)
    stdin = shlex.quote("".join(f"{line}\n" for line in input_lines))
    tool_line = f"printf %s {stdin} | timeout {TOOL_TIMEOUT} {shlex.quote(executable)}"
    done = compute.remote_result(host, f"cd {remote} && {tool_line} > {tool}.log 2>&1")
    written = _written_files(host, remote, inputs)
    potcars = [_remove_potcar(host, remote, name) for name in written if _is_potcar(name)]
    kept = {name: sha for name, sha in written.items() if not _is_potcar(name)}
    collected, left = _bring_back(host, remote, local, kept)
    result = {"exit": done.returncode, "remote_dir": remote, "potcars": potcars}
    if left:
        result["left_on_cluster"] = left
    outputs = tasks.file_records(root, collected)
    arguments = {"tool": tool, "executable": executable, "input": input_lines}
    files = tasks.file_records(root, inputs)
    tasks.record(
        root,
        task_id,
        None,
        "tool-run",
        inputs=files,
        outputs=outputs,
        arguments=arguments,
        result=result,
    )
    return {"task": task_id, "tool": tool, "input": input_lines} | result | {"collected": outputs}


def _tool_path(tool: str) -> str:
    if not TOOL_NAME.fullmatch(tool):
        raise ValueError("a tool name uses lowercase letters, digits and _")
    setting = TOOL_SETTING.format(tool.upper())
    path = config.setting(setting)
    if not path:
        raise ValueError(f"{tool} is not a listed tool; the owner sets {setting} to its path")
    if not path.startswith("/") or ".." in path.split("/"):
        raise ValueError(f"{setting} must be an absolute path")
    return compute.plain_name(path, "tool path")


def _input_files(root: Path, task_id: str, paths: list[Path]) -> list[Path]:
    inputs = tasks.task_files(root, task_id, paths)
    names = [path.name for path in inputs]
    if any(not path.is_file() for path in inputs) or len(set(names)) != len(names):
        raise ValueError("give the tool files with distinct names; they share one folder")
    for name in names:
        if not cooking.RELATIVE_PATH.fullmatch(name):
            raise ValueError(f"{name!r} must use only letters, digits and . _ + -")
    return inputs


def _new_folders(root: Path, task_id: str, tool: str) -> tuple[Path, str]:
    """The run's local folder (made now, so a failed run never reuses its number) and remote one."""
    remote_root = compute.remote_root()
    if not remote_root:
        raise ValueError("set MATERIALS_REMOTE_ROOT to the remote folder that holds runs/")
    runs = tasks.task_folder(root, task_id) / "code" / TOOL_RUNS
    numbers = [int(path.name.split("-", 1)[0]) for path in runs.glob("*-*")]
    name = f"{max(numbers, default=0) + 1}-{tool}"
    (runs / name).mkdir(parents=True)
    return runs / name, f"{remote_root}/runs/{task_id}/tools/{name}"


def _written_files(host: str, remote: str, inputs: list[Path]) -> dict[str, str]:
    """Files in the run folder that the tool made or changed, with their SHA-256."""
    listing = compute.remote_run(host, f"cd {remote} && find . -type f -exec sha256sum {{}} +")
    found = dict((m[2], m[1]) for line in listing.splitlines() if (m := CHECKSUM_LINE.match(line)))
    sent = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}
    return {name: sha for name, sha in sorted(found.items()) if sent.get(name) != sha}


def _is_potcar(name: str) -> bool:
    return name.rsplit("/", 1)[-1] == POTCAR


def _remove_potcar(host: str, remote: str, name: str) -> dict[str, Any]:
    """POTCARs are licensed: keep the TITEL lines, delete the file where it was written."""
    quoted = shlex.quote(name)
    output = compute.remote_run(host, f"cd {remote} && grep -h TITEL {quoted}; rm {quoted}")
    return {"file": name, "titel": [line.strip() for line in output.splitlines() if line.strip()]}


def _bring_back(
    host: str, remote: str, local: Path, written: dict[str, str]
) -> tuple[list[Path], list[str]]:
    collected, left = [], []
    for name, sha in written.items():
        if not cooking.RELATIVE_PATH.fullmatch(name):
            left.append(name)
            continue
        path = local / name
        path.parent.mkdir(parents=True, exist_ok=True)
        compute.copy_from(host, f"{remote}/{name}", path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError(f"the copy of {name} has another checksum than on the cluster")
        collected.append(path)
    return collected, left
