"""Skill commands run as written: a broken pattern in a skill would mislead the agent."""

import re
import shutil
import subprocess
from importlib.resources import files
from pathlib import Path

import pytest

from materials_kitchen.paths import PROJECT_ROOT

SKILLS = PROJECT_ROOT / ".agents" / "skills"
SKILL_DATA = Path(__file__).parent / "data" / "skills"
REAL_OUTCAR = files("ase") / "test" / "testdata" / "vasp" / "OUTCAR_example_1"
# Real outputs: cu-eam-md attempt 1 (LAMMPS 23 Jun 2022) and si-mlip-check attempt 2 (MACE
# relaxation); the MD log is ASE 3.30's MDLogger output for a short EMT Cu run.
REAL_LAMMPS_LOG = SKILL_DATA / "cu-eam-md.log.lammps"
REAL_ASE_RELAX_LOG = SKILL_DATA / "si-mace-relax.log"
REAL_ASE_MD_LOG = SKILL_DATA / "cu-emt-md.log"
SHELL_BLOCK = re.compile(r"```sh\n(.*?)```", re.DOTALL)
COMMAND_TIMEOUT_SECONDS = 30

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def run_skill_commands(skill: str, files_by_name: dict[str, Path]) -> str:
    """Run every shell block of a skill, exactly as written, with its file names replaced."""
    script = "\n".join(SHELL_BLOCK.findall((SKILLS / skill / "SKILL.md").read_text("utf-8")))
    for name, path in files_by_name.items():
        script = script.replace(name, str(path))
    result = subprocess.run(
        ["bash", "-c", script],
        capture_output=True,
        text=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    assert not result.stderr, result.stderr
    return result.stdout


@pytest.fixture(scope="module")
def outcar_outputs() -> str:
    if not Path(str(REAL_OUTCAR)).is_file():
        pytest.skip("needs ASE's OUTCAR test data")
    return run_skill_commands("vasp-outcar", {"OUTCAR": Path(str(REAL_OUTCAR))})


@pytest.fixture(scope="module")
def lammps_outputs() -> str:
    return run_skill_commands("lammps-log", {"log.lammps": REAL_LAMMPS_LOG})


@pytest.fixture(scope="module")
def ase_outputs() -> str:
    return run_skill_commands(
        "ase-log", {"relax.log": REAL_ASE_RELAX_LOG, "md.log": REAL_ASE_MD_LOG}
    )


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
def test_outcar_skill_commands_find_the_facts_ase_reads(outcar_outputs: str, expected: str) -> None:
    assert expected in outcar_outputs


@pytest.mark.parametrize(
    "expected",
    [
        "1\nLAMMPS (23 Jun 2022 - Update 3)\n",
        "units           metal",
        "389:Loop time of 5.38271 on 4 procs for 10000 steps with 864 atoms",
        "Stopping criterion = force tolerance",
        "run 2 last:          15  -3058.56",
        "run 4 last:       20000   20             282.91609",
        "Temp mean 298.761 std 7.53164 first 292.77387 last 282.91609 n 101",
        "Dangerous builds = 0",
        "Performance: 160.514 ns/day",
    ],
)
def test_lammps_skill_commands_find_the_facts_in_a_real_log(
    lammps_outputs: str, expected: str
) -> None:
    assert expected in lammps_outputs


def test_lammps_skill_finds_no_errors_in_a_clean_run(lammps_outputs: str) -> None:
    assert "ERROR" not in lammps_outputs


@pytest.mark.parametrize(
    "expected",
    [
        "run 1: BFGS:    3 17:45:20      -10.767120        0.000006  -> below fmax 0.01",
        "T[K] mean 117.527 std 42.4985 first 221.5 last 99.2 n 11",
    ],
)
def test_ase_skill_commands_find_the_facts_in_real_logs(ase_outputs: str, expected: str) -> None:
    assert expected in ase_outputs
