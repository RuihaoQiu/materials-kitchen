"""Rules in skills keep the playbook format: a rule missing its evidence or origin can't be checked."""

import re

import pytest

from materials_kitchen.paths import PROJECT_ROOT

SKILLS = PROJECT_ROOT / ".agents" / "skills"
RULES_SECTION = re.compile(r"^## Rules from experience\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)
RULE = re.compile(r"^### (.+?)\n(.*?)(?=^### |\Z)", re.MULTILINE | re.DOTALL)
FIELD = re.compile(r"^- \*\*(.+?):\*\* (.+)$", re.MULTILINE)
FIELD_NAMES = ["Applies when", "Do", "Why", "Check", "Evidence", "Origin"]
ORIGIN = re.compile(r"benchmark \(.+\)|owner's work|literature")


def playbook_rules() -> list[tuple[str, str, dict[str, str]]]:
    """Every rule as (skill, title, fields), with the fields in the order written."""
    rules = []
    for skill in sorted(SKILLS.glob("*/SKILL.md")):
        section = RULES_SECTION.search(skill.read_text(encoding="utf-8"))
        for title, body in RULE.findall(section[1] if section else ""):
            rules.append((skill.parent.name, title, dict(FIELD.findall(body))))
    return rules


RULES = playbook_rules()
RULE_IDS = [f"{skill}: {title}" for skill, title, _ in RULES]


@pytest.mark.parametrize("fields", [fields for *_, fields in RULES], ids=RULE_IDS)
def test_rule_has_the_six_fields_in_order(fields: dict[str, str]) -> None:
    assert list(fields) == FIELD_NAMES


@pytest.mark.parametrize("fields", [fields for *_, fields in RULES], ids=RULE_IDS)
def test_rule_origin_is_a_named_benchmark_the_owners_work_or_literature(
    fields: dict[str, str],
) -> None:
    assert ORIGIN.fullmatch(fields.get("Origin", ""))


def test_playbook_doc_names_every_field() -> None:
    doc = (PROJECT_ROOT / "docs" / "PLAYBOOK.md").read_text(encoding="utf-8")
    assert [name for name, _ in FIELD.findall(doc)] == FIELD_NAMES
