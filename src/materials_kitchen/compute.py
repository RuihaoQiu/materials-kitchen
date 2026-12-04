"""Read-only remote compute inspection and a mock job budget."""

import re
import shlex
import shutil
import subprocess

from materials_kitchen import config
from materials_kitchen.engines import BACKENDS


def compute_inventory():
    """Check configured engine names on the approved remote host."""
    host = config.setting("MATERIALS_COMPUTE_SSH")
    if not host:
        return {"status": "pending", "reason": "configure MATERIALS_COMPUTE_SSH"}
    remote = {}
    for name, item in BACKENDS.items():
        if "command" not in item:
            continue
        binary = config.setting(f"REMOTE_{item['setting']}") or item["command"]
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
    host = config.setting("MATERIALS_COMPUTE_SSH")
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
