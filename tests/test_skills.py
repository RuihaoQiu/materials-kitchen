"""Skill commands run as written: a broken pattern in a skill would mislead the agent."""

import re
import shutil
import subprocess
from importlib.resources import files
from pathlib import Path

import pytest

from materials_kitchen.paths import PROJECT_ROOT

OUTCAR_SKILL = PROJECT_ROOT / ".agents" / "skills" / "vasp-outcar" / "SKILL.md"
REAL_OUTCAR = files("ase") / "test" / "testdata" / "vasp" / "OUTCAR_example_1"
SHELL_BLOCK = re.compile(r"```sh\n(.*?)```", re.DOTALL)
COMMAND_TIMEOUT_SECONDS = 30

pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or not Path(str(REAL_OUTCAR)).is_file(),
    reason="needs bash and ASE's OUTCAR test data",
)


@pytest.fixture(scope="module")
def outputs() -> str:
    """Run every shell block of the skill, exactly as written, on a real OUTCAR."""
    script = "\n".join(SHELL_BLOCK.findall(OUTCAR_SKILL.read_text(encoding="utf-8")))
    result = subprocess.run(
        ["bash", "-c", script.replace("OUTCAR", str(REAL_OUTCAR))],
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    assert not result.stderr, result.stderr
    return result.stdout


@pytest.mark.parametrize(
    "expected",
    [
        "ionic 1 electronic 63",
        "aborting loop because EDIFF is reached",
        "free  energy   TOTEN  =       -68.22868532 eV",
        "energy(sigma->0) =      -68.23102426",
        "\n2.39591\n",
        "external pressure =       -4.46 kB",
        "Elapsed time (sec):      124.967",
    ],
)
def test_outcar_skill_commands_find_the_facts_ase_reads(outputs: str, expected: str) -> None:
    assert expected in outputs
