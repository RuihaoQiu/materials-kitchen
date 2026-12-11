"""The version stamp: which MK commit and which guidance an attempt was created under.

The guidance is the house rules, the chef briefs and the skills. The stamp ties a result to a
release; it does not say which of those files a chef read.
"""

import hashlib
import subprocess
from pathlib import Path
from typing import Any

GUIDANCE = ("AGENTS.md", ".agents")
# Files the operating system or Python leaves behind; they are not guidance.
IGNORED_NAMES = (".DS_Store", "__pycache__")
GIT_TIMEOUT_SECONDS = 15


def version_stamp(project_root: Path) -> dict[str, Any]:
    """The checkout's commit, whether it has uncommitted changes, and a digest of its guidance.

    The commit and the dirty flag are None when the folder is not a git checkout.
    """
    commit = _git(project_root, "rev-parse", "HEAD")
    changes = None if commit is None else _git(project_root, "status", "--porcelain")
    return {
        "commit": commit,
        "dirty": None if changes is None else bool(changes),
        "guidance_sha256": _guidance_sha256(project_root),
    }


def _git(project_root: Path, *arguments: str) -> str | None:
    command = ["git", "--no-optional-locks", "-C", str(project_root), *arguments]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _guidance_sha256(project_root: Path) -> str:
    digest = hashlib.sha256()
    for path in _guidance_files(project_root):
        digest.update(path.relative_to(project_root).as_posix().encode() + b"\0")
        digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


def _guidance_files(project_root: Path) -> list[Path]:
    files = []
    for name in GUIDANCE:
        path = project_root / name
        files.extend([path] if path.is_file() else sorted(path.rglob("*")))
    return [
        path
        for path in files
        if path.is_file() and not any(part in IGNORED_NAMES for part in path.parts)
    ]
