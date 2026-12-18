"""A chef's result in a form the live page can show: numbers, checks, plots and the method.

The chef's analysis writes the file and decides what passes; the kitchen checks only its form.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from materials_kitchen import storage, tasks

RESULT_RECORD = "result.json"
LIMIT_BYTES = 1024 * 1024
PLOT_STYLES = ("points", "line")
# The page has three colors that stay apart for color-blind readers; split a busier plot.
MAX_SERIES = 3
Check = Callable[[Any, str], None]


def record_result(root: Path, task_id: str, attempt: int, path: Path) -> dict[str, Any]:
    """Check the chef's result file and keep a copy with the attempt; a later one replaces it."""
    source = tasks.task_files(root, task_id, [path])[0]
    if source.stat().st_size > LIMIT_BYTES:
        raise ValueError(f"{source.name} is over {LIMIT_BYTES} bytes; plot fewer points")
    result = json.loads(source.read_text(encoding="utf-8"), parse_constant=_refuse_constant)
    _result(result, "")
    scripts = tasks.task_files(root, task_id, _script_paths(root, task_id, result))
    storage.write_json(tasks.attempt_folder(root, task_id, attempt) / RESULT_RECORD, result)
    files = tasks.file_records(root, [source, *scripts])
    shown = {"values": result["values"], "checks": result["checks"]}
    tasks.record(root, task_id, attempt, "result", inputs=files, result=shown)
    return result


def saved_result(root: Path, task_id: str, attempt: int) -> dict[str, Any] | None:
    path = tasks.attempt_folder(root, task_id, attempt) / RESULT_RECORD
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _script_paths(root: Path, task_id: str, result: dict[str, Any]) -> list[Path]:
    # The page finds a script by its path from the task's folder, wherever the chef ran from.
    return [tasks.task_folder(root, task_id) / name for name in result["scripts"]]


def _refuse_constant(name: str) -> None:
    raise ValueError(f"the result holds {name}, which is not a number")


def _text(part: Any, where: str) -> None:
    _require(isinstance(part, str) and bool(part.strip()), where, "text")


def _unit(part: Any, where: str) -> None:
    _require(isinstance(part, str), where, 'text ("" for a number without a unit)')


def _number(part: Any, where: str) -> None:
    _require(isinstance(part, int | float) and not isinstance(part, bool), where, "a number")


def _maybe_number(part: Any, where: str) -> None:
    if part is not None:
        _number(part, where)


def _verdict(part: Any, where: str) -> None:
    _require(part is None or isinstance(part, bool), where, "true, false or null (pending)")


def _style(part: Any, where: str) -> None:
    _require(part in PLOT_STYLES, where, f"one of {', '.join(PLOT_STYLES)}")


def _point(part: Any, where: str) -> None:
    if part is None:  # a break in a line, as between two bands
        return
    _require(isinstance(part, list) and len(part) == 2, where, "[x, y], or null for a break")
    for number in part:
        _number(number, where)


def _list(check: Check, least: int = 0, most: int | None = None) -> Check:
    def check_list(part: Any, where: str) -> None:
        fits = isinstance(part, list) and len(part) >= least and (most is None or len(part) <= most)
        limit = f" of at most {most}" if most else ""
        _require(fits, where, f"a list{limit}" + (f" with at least {least}" if least else ""))
        for index, item in enumerate(part):
            check(item, f"{where}[{index}]")

    return check_list


def _object(required: dict[str, Check], optional: dict[str, Check] | None = None) -> Check:
    known = required | (optional or {})

    def check_object(part: Any, where: str) -> None:
        _require(isinstance(part, dict), where or "the result", "an object")
        prefix = f"{where}." if where else ""
        for name in part:
            _require(name in known, f"{prefix}{name}", f"one of {', '.join(known)}")
        for name, check in known.items():
            if name in required or name in part:
                check(part.get(name), f"{prefix}{name}")

    return check_object


def _require(holds: bool, where: str, expected: str) -> None:
    if not holds:
        raise ValueError(f"{where} must be {expected}")


_value = _object(
    {"name": _text, "value": _number, "unit": _unit},
    {"uncertainty": _number, "reference": _object({"value": _number, "source": _text})},
)
_check_form = _object(
    {"name": _text, "value": _maybe_number, "limit": _text, "passed": _verdict}, {"unit": _unit}
)


def _check(part: Any, where: str) -> None:
    """A check has a value and a verdict, or neither while it waits on other work (pending)."""
    _check_form(part, where)
    if part["passed"] is not None:
        _number(part["value"], f"{where}.value")


_series = _object({"name": _text, "points": _list(_point, least=1)}, {"style": _style})
_plot = _object(
    {"title": _text, "x": _text, "y": _text, "series": _list(_series, least=1, most=MAX_SERIES)}
)
_result = _object(
    {
        "method": _text,
        "scripts": _list(_text),
        "values": _list(_value, least=1),
        "checks": _list(_check),
    },
    {"plots": _list(_plot)},
)
