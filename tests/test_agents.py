"""Chef briefs load as Claude Code agents: a bad name or a missing skill is silently ignored."""

import re
from pathlib import Path

import pytest

from materials_kitchen.paths import PROJECT_ROOT

AGENTS = PROJECT_ROOT / ".agents" / "agents"
SKILLS = PROJECT_ROOT / ".agents" / "skills"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
BRIEFS = sorted(AGENTS.glob("*.md"))


def frontmatter(brief: Path) -> dict[str, str | list[str]]:
    """Read the flat `key: value` and `key:` + `  - item` frontmatter the briefs use."""
    fields: dict[str, str | list[str]] = {}
    match = FRONTMATTER.match(brief.read_text(encoding="utf-8"))
    assert match, f"{brief.name} has no frontmatter"
    key = ""
    for line in match[1].splitlines():
        if line.startswith("  - "):
            fields.setdefault(key, [])
            fields[key].append(line.removeprefix("  - ").strip())
        else:
            key, _, value = line.partition(":")
            if value.strip():
                fields[key] = value.strip()
    return fields


def test_the_brigade_has_its_head_chef_station_chefs_and_taster() -> None:
    assert [brief.stem for brief in BRIEFS] == [
        "dft-chef",
        "head-chef",
        "md-chef",
        "ml-chef",
        "taster",
    ]


@pytest.mark.parametrize("brief", BRIEFS, ids=lambda brief: brief.stem)
def test_agent_name_matches_its_file(brief: Path) -> None:
    assert frontmatter(brief).get("name") == brief.stem


@pytest.mark.parametrize("brief", BRIEFS, ids=lambda brief: brief.stem)
def test_agent_has_a_description(brief: Path) -> None:
    assert frontmatter(brief).get("description")


@pytest.mark.parametrize("brief", BRIEFS, ids=lambda brief: brief.stem)
def test_agent_preloads_only_skills_that_exist(brief: Path) -> None:
    missing = [
        skill
        for skill in frontmatter(brief).get("skills", [])
        if not (SKILLS / skill / "SKILL.md").is_file()
    ]
    assert missing == []


def test_claude_code_finds_the_briefs() -> None:
    assert (PROJECT_ROOT / ".claude" / "agents").resolve() == AGENTS.resolve()
