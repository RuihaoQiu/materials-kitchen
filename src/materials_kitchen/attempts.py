"""Recooking: start an attempt from its parent, correct an attempt's description, compare two.

Every copy is logged with the checksums of both ends, so the ledger links a new attempt's
inputs to the parent files they came from. What to change is the chef's call.
"""

import difflib
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from materials_kitchen import storage, tasks

INPUTS = "inputs"
OUTPUTS = "outputs"
USE_SEPARATOR = "="
DIFF_LIMIT_BYTES = 64 * 1024
CORRECTABLE = ("change", "reason")
VERDICTS = ("passed", "failed")


def recook(
    root: Path,
    task_id: str,
    *,
    change: str,
    reason: str,
    derived_from: int | None = None,
    empty: bool = False,
    uses: tuple[str, ...] = (),
    remote_uses: tuple[str, ...] = (),
) -> int:
    """Create a new attempt holding a copy of the parent's inputs, then any outputs it reuses.

    A remote use is only planned here: `mk submit` copies that output on the cluster. Unless the
    attempt starts empty, it keeps the parent's planned remote uses, as it keeps its inputs; a
    use given again for the same input replaces the kept one.
    """
    parent = tasks.resolve_attempt(root, task_id, derived_from)
    parent_folder = tasks.attempt_folder(root, task_id, parent)
    planned = [_planned_use(parent_folder / OUTPUTS, use) for use in uses]
    remote = [_planned_remote_use(root, task_id, parent, use) for use in remote_uses]
    if not empty:
        given = {use["input"] for use in remote}
        kept = [use for use in remote_uses_of(parent_folder) if use["input"] not in given]
        remote = kept + remote
        _require_folders(parent_folder / INPUTS, remote)
    number = tasks.create_attempt(root, task_id, change=change, reason=reason, derived_from=parent)
    if not empty:
        _copy_inputs(root, task_id, parent, number)
    for output, name in planned:
        _use_output(root, task_id, number, parent_folder / OUTPUTS / output, name)
    if remote:
        _plan_remote_uses(root, task_id, number, remote)
    return number


def correct(
    root: Path, task_id: str, attempt: int, *, change: str | None, reason: str | None
) -> dict[str, Any]:
    """Replace an attempt's change or reason, keeping the earlier text and logging the fix."""
    corrected = {key: value for key, value in (("change", change), ("reason", reason)) if value}
    if not corrected:
        raise ValueError("give the corrected --change, --reason or both")
    path = tasks.attempt_folder(root, task_id, attempt) / tasks.ATTEMPT_RECORD
    details = json.loads(path.read_text(encoding="utf-8"))
    previous = {key: details[key] for key in corrected} | {"corrected_at": storage.utc_now()}
    details |= corrected
    details.setdefault("corrections", []).append(previous)
    storage.write_json(path, details)
    arguments = {"previous": previous, "corrected": corrected}
    tasks.record(root, task_id, attempt, "correct", arguments=arguments)
    return details


def record_outcome(
    root: Path, task_id: str, attempt: int, verdict: str, note: str
) -> dict[str, Any]:
    """Keep the chef's verdict on an attempt against its acceptance criteria, with the reason."""
    if verdict not in VERDICTS:
        raise ValueError(f"the verdict is one of {', '.join(VERDICTS)}")
    if not note.strip():
        raise ValueError("give a --note saying which criteria passed or failed")
    path = tasks.attempt_folder(root, task_id, attempt) / tasks.ATTEMPT_RECORD
    details = json.loads(path.read_text(encoding="utf-8"))
    outcome = {"verdict": verdict, "note": note}
    details.setdefault("outcomes", []).append(outcome | {"recorded_at": storage.utc_now()})
    storage.write_json(path, details)
    tasks.record(root, task_id, attempt, "outcome", result=outcome)
    return outcome


def compare(root: Path, task_id: str, first: int, second: int) -> dict[str, Any]:
    """What differs between two attempts: inputs with line diffs, outputs by checksum."""
    for number in (first, second):
        tasks.resolve_attempt(root, task_id, number)
    return {
        "task": task_id,
        "attempts": [first, second],
        INPUTS: _compare_folder(root, task_id, first, second, INPUTS, with_diff=True),
        OUTPUTS: _compare_folder(root, task_id, first, second, OUTPUTS, with_diff=False),
    }


def _planned_use(parent_outputs: Path, use: str) -> tuple[str, str]:
    name, separator, output = use.partition(USE_SEPARATOR)
    if not separator:
        raise ValueError(f"--use takes INPUT=OUTPUT, e.g. vasp/POSCAR=vasp/CONTCAR, not {use!r}")
    _plain_path(name, "the input name")
    _plain_path(output, "the output")
    if not (parent_outputs / output).is_file():
        raise ValueError(f"the parent attempt has no output {output}; collect it first")
    return output, name


def _planned_remote_use(root: Path, task_id: str, parent: int, use: str) -> dict[str, Any]:
    name, separator, output = use.partition(USE_SEPARATOR)
    if not separator:
        raise ValueError(
            f"--use-remote takes INPUT=OUTPUT, e.g. vasp/CHGCAR=vasp/CHGCAR, not {use!r}"
        )
    _plain_path(name, "the input name")
    _plain_path(output, "the output")
    entries = tasks.ledger_entries(root, task_id)
    if not any(e["action"] == "submit" and e["attempt"] == parent for e in entries):
        raise ValueError(f"attempt {parent} has not been submitted, so it has no outputs to reuse")
    return {"input": name, "output": output, "from_attempt": parent}


def remote_uses_of(attempt_folder: Path) -> list[dict[str, Any]]:
    """The outputs of earlier attempts this attempt takes on the cluster at submit."""
    record = attempt_folder / tasks.ATTEMPT_RECORD
    return json.loads(record.read_text(encoding="utf-8")).get("remote_uses", [])


def _require_folders(inputs: Path, uses: list[dict[str, Any]]) -> None:
    """The cluster copies each file into its folder of the inputs, so that folder must exist."""
    for use in uses:
        folder = Path(use["input"]).parent
        if not (inputs / folder).is_dir():
            raise ValueError(f"the inputs have no folder {folder} for {use['input']}; add it first")


def _plan_remote_uses(root: Path, task_id: str, number: int, uses: list[dict[str, Any]]) -> None:
    path = tasks.attempt_folder(root, task_id, number) / tasks.ATTEMPT_RECORD
    details = json.loads(path.read_text(encoding="utf-8"))
    storage.write_json(path, details | {"remote_uses": uses})
    tasks.record(root, task_id, number, "use-remote", arguments={"uses": uses})


def _plain_path(text: str, what: str) -> None:
    path = Path(text)
    if not text or path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{what} must be a plain path inside the attempt, not {text!r}")


def _copy_inputs(root: Path, task_id: str, parent: int, number: int) -> None:
    source = tasks.attempt_folder(root, task_id, parent) / INPUTS
    target = tasks.attempt_folder(root, task_id, number) / INPUTS
    originals = sorted(path for path in source.rglob("*") if path.is_file())
    if not originals:
        return
    copies = [target / path.relative_to(source) for path in originals]
    for original, copy in zip(originals, copies, strict=True):
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, copy)
    tasks.record(
        root,
        task_id,
        number,
        "copy-inputs",
        inputs=tasks.file_records(root, originals),
        outputs=tasks.file_records(root, copies),
        arguments={"from_attempt": parent},
    )


def _use_output(root: Path, task_id: str, number: int, output: Path, name: str) -> None:
    target = tasks.attempt_folder(root, task_id, number) / INPUTS / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(output, target)
    tasks.record(
        root,
        task_id,
        number,
        "use-output",
        inputs=tasks.file_records(root, [output]),
        outputs=tasks.file_records(root, [target]),
        arguments={"name": name},
    )


def _compare_folder(
    root: Path, task_id: str, first: int, second: int, kind: str, *, with_diff: bool
) -> dict[str, Any]:
    a = _files(tasks.attempt_folder(root, task_id, first) / kind)
    b = _files(tasks.attempt_folder(root, task_id, second) / kind)
    changed = []
    for name in sorted(a.keys() & b.keys()):
        if _sha256(a[name]) == _sha256(b[name]):
            continue
        changed.append({"path": name} | ({"diff": _diff(a[name], b[name])} if with_diff else {}))
    return {
        f"only_in_{first}": sorted(a.keys() - b.keys()),
        f"only_in_{second}": sorted(b.keys() - a.keys()),
        "changed": changed,
    }


def _files(folder: Path) -> dict[str, Path]:
    return {
        path.relative_to(folder).as_posix(): path for path in folder.rglob("*") if path.is_file()
    }


def _diff(first: Path, second: Path) -> list[str] | None:
    """Changed lines of two small text files; None for binary or large files."""
    texts = [_small_text(path) for path in (first, second)]
    if None in texts:
        return None
    lines = difflib.unified_diff(texts[0].splitlines(), texts[1].splitlines(), lineterm="", n=0)
    return [line for line in lines if line[:1] in "+-" and line[:3] not in ("+++", "---")]


def _small_text(path: Path) -> str | None:
    if path.stat().st_size > DIFF_LIMIT_BYTES:
        return None
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
