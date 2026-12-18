"""One row of facts per task, so an agent can pick the earlier tasks worth reading."""

import re
from pathlib import Path
from typing import Any

from materials_kitchen import cooking, task_view, tasks

OUTCOME_NOTE_LIMIT = 300
CHEF_LINE = re.compile(r"\AChef: *(\S+)")


def task_rows(root: Path, task_ids: list[str]) -> list[dict[str, Any]]:
    """The named tasks, or every task: chef, stage, latest verdict and cost, latest work first."""
    for task_id in task_ids:
        tasks.task_folder(root, task_id)  # an unknown ID raises
    shown = task_view.task_list(root)
    return [_row(root, task) for task in shown if not task_ids or task["task"] in task_ids]


def _row(root: Path, shown: dict[str, Any]) -> dict[str, Any]:
    task_id = shown["task"]
    history = tasks.summary(root, task_id)["attempts"]
    cost = cooking.task_core_hours(root, task_id)
    return {
        "task": task_id,
        "goal": shown["goal"],
        "chef": _chef(tasks.task_folder(root, task_id) / "plan.md"),
        "stage": shown["stage"],
        "outcome": _latest_outcome(history),
        "jobs": sum("submit" in attempt["actions"] for attempt in history),
        "core_hours_used": cost["task_core_hours_used"],
        "jobs_without_usage": len(cost["jobs_without_usage"]),
        "updated_at": shown["updated_at"],
    }


def _chef(plan: Path) -> str | None:
    named = CHEF_LINE.match(plan.read_text(encoding="utf-8")) if plan.is_file() else None
    return named[1] if named else None


def _latest_outcome(history: list[dict[str, Any]]) -> dict[str, Any] | None:
    judged = [attempt for attempt in history if attempt["outcome"]]
    if not judged:
        return None
    outcome = judged[-1]["outcome"]
    note = outcome["note"]
    if len(note) > OUTCOME_NOTE_LIMIT:
        note = note[:OUTCOME_NOTE_LIMIT] + "…"
    return {"attempt": judged[-1]["number"], "verdict": outcome["verdict"], "note": note}
