"""Remote compute over SSH: read-only checks, commands, file copies, and a mock job budget."""

import re
import shlex
import shutil
import subprocess

from materials_kitchen import config
from materials_kitchen.engines import BACKENDS

PLAIN_NAME = re.compile(r"[A-Za-z0-9_./+-]+")
SSH_OPTIONS = ["-oBatchMode=yes", "-oConnectTimeout=8", "-oStrictHostKeyChecking=yes"]
# OpenSSH 9+ scp defaults to SFTP; older servers then fail to create subfolders, so use scp.
SCP_OPTIONS = [*SSH_OPTIONS, "-O"]
TRANSFER_TIMEOUT = 300
REASON_LIMIT = 500
# ssh exits with 255 when it cannot connect, so the remote command never ran.
SSH_FAILED = 255
SCHEDULERS = {
    "slurm": {
        "job_id": r"[0-9]+(?:_[0-9]+)?",
        "list": ["sinfo", "--noheader", "--format=%P|%a|%l|%D|%G"],
        "job": ["squeue", "--noheader", "--format=%i|%T|%M", "--jobs"],
    },
    "lsf": {
        "job_id": r"[0-9]+(?:\[[0-9]+\])?",
        "list": ["bqueues", "-noheader", "-o", "queue_name status njobs pend run delimiter='|'"],
        "job": ["bjobs", "-noheader", "-o", "jobid stat run_time delimiter='|'"],
    },
}


POTCAR_LIBRARY = "library/potcars"


def remote_root():
    """The approved remote folder that holds MK's library, models, runtimes and runs."""
    root = config.setting("MATERIALS_REMOTE_ROOT")
    unsafe = root and (not root.startswith("/") or ".." in root.split("/"))
    if unsafe or (root and not PLAIN_NAME.fullmatch(root)):
        raise ValueError("MATERIALS_REMOTE_ROOT must be an absolute path without shell syntax")
    return root


def remote_potcar_check():
    """Count POTCARs in the remote library by name only; their licensed contents are never read."""
    host = config.setting("MATERIALS_COMPUTE_SSH")
    if not host:
        return {"status": "pending", "evidence": "configure MATERIALS_COMPUTE_SSH"}
    library = f"{remote_root()}/{POTCAR_LIBRARY}"
    result = remote_read(host, ["bash", "-c", f"ls -d {library}/*/*/POTCAR | wc -l"])
    if result.get("status") != "verified read-only":
        return {"status": "failed", "evidence": result.get("reason") or "remote listing failed"}
    count = int(result["rows"][0])
    if not count:
        return {"status": "pending", "evidence": f"no POTCARs under {library}/<set>/<element>/"}
    return {"status": "verified remote directory", "evidence": f"{count} POTCARs under {library}"}


def plain_name(value, what):
    if value.startswith("-") or not PLAIN_NAME.fullmatch(value):
        raise ValueError(f"remote {what} must be a plain name or path")
    return value


def compute_inventory():
    """Check configured engine names on the approved remote host."""
    host = config.setting("MATERIALS_COMPUTE_SSH")
    if not host:
        return {"status": "pending", "reason": "configure MATERIALS_COMPUTE_SSH"}
    remote = {}
    for name, item in BACKENDS.items():
        if "command" not in item:
            continue
        remote[name] = remote_engine_check(host, item["setting"], item["command"])
    return remote


def remote_engine_check(host, setting, default_binary):
    binary = plain_name(config.setting(f"REMOTE_{setting}") or default_binary, "executable")
    module = config.setting(f"REMOTE_{setting.removesuffix('_EXECUTABLE')}_MODULE")
    if module:
        lookup = f"module load {plain_name(module, 'module')} && command -v {binary}"
        result = remote_read(host, ["bash", "-lc", lookup])
    else:
        result = remote_read(host, ["command", "-v", binary])
    if result.get("status") == "failed" and not result.get("reason"):
        loaded = f" after module load {module}" if module else ""
        result["reason"] = f"{binary} not found on the remote PATH{loaded}"
    return result


def checked_host(host):
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*", host):
        raise ValueError("use an SSH config alias or user@hostname")
    return host


def remote_read(host, command):
    return read_command(["ssh", *SSH_OPTIONS, checked_host(host), shlex.join(command)])


def remote_run(host, line):
    """Run one shell line on the remote host; return its output or raise with its error."""
    return _transfer(["ssh", *SSH_OPTIONS, checked_host(host), line])


def copy_to(host, paths, remote_dir):
    """Copy local files and folders into an existing remote folder."""
    return _transfer(
        ["scp", *SCP_OPTIONS, "-r", *map(str, paths), f"{checked_host(host)}:{remote_dir}/"]
    )


def copy_from(host, remote_path, local_path):
    return _transfer(["scp", *SCP_OPTIONS, f"{checked_host(host)}:{remote_path}", str(local_path)])


def remote_result(host, line):
    """Run one shell line on the remote host and return it finished, whatever its exit status."""
    result = _run(["ssh", *SSH_OPTIONS, checked_host(host), line])
    if result.returncode == SSH_FAILED:
        raise ValueError(f"ssh failed: {result.stderr[:REASON_LIMIT].strip()}")
    return result


def _transfer(command):
    result = _run(command)
    if result.returncode:
        raise ValueError(f"remote command failed: {result.stderr[:REASON_LIMIT].strip()}")
    return result.stdout


def _run(command):
    try:
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=TRANSFER_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{command[0]} timed out after {TRANSFER_TIMEOUT} s") from exc


def scheduler_check(job_id=None):
    name = config.setting("MATERIALS_SCHEDULER") or "slurm"
    if name not in SCHEDULERS:
        raise ValueError(f"MATERIALS_SCHEDULER must be one of {', '.join(SCHEDULERS)}")
    scheduler = SCHEDULERS[name]
    if job_id is not None and not re.fullmatch(scheduler["job_id"], job_id):
        raise ValueError(f"expected a {name} job ID")
    command = [*scheduler["job"], job_id] if job_id else scheduler["list"]
    host = config.setting("MATERIALS_COMPUTE_SSH")
    if host:
        result = remote_read(host, command)
    elif shutil.which(command[0]):
        result = read_command(command)
    else:
        return {"status": "pending", "reason": f"configure SSH access or a local {name} client"}
    if job_id and result.get("rows") == []:
        return {"status": "not found", "reason": f"{name} reports no job {job_id}"}
    return result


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
