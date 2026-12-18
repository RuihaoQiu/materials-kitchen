"""Skill commands run as written: a broken pattern in a skill would mislead the agent."""

import json
import re
import shutil
import subprocess
from hashlib import sha256
from importlib.resources import files
from pathlib import Path

import pytest
from test_playbook import playbook_rules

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
ASE_OUTCAR_ATOMS = 18

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")


def run_skill_commands(skill: str, files_by_name: dict[str, Path | str]) -> str:
    """Run every shell block of a skill, exactly as written, with its names replaced."""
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


# A 3-atom slab: the bottom atom is held, the middle one moves along z only.
SLAB_POSCAR_HEAD = "slab\n1.0\n2.5 0 0\n0 2.5 0\n0 0 20\n"
SLAB_POSCAR_ATOMS = """3
Selective dynamics
Direct
0 0 0 F F F
0 0 0.1 F F T
0 0 0.2 T T T
"""
FORCE_RULE = " " + "-" * 83 + "\n"
FIRST_STEP_FORCES = ["0 0 0.5", "0.5 0 0.5", "0.5 0.5 0.5"]
# The held atom's force and the middle atom's x force are not counted; the largest left is 0.003.
LAST_STEP_FORCES = ["0 0 0.30", "0.40 0 0.003", "0.0012 0.0016 0"]


def force_block(forces: list[str]) -> str:
    rows = "".join(f"      0.0      0.0      0.0      {force}\n" for force in forces)
    header = " POSITION                                       TOTAL-FORCE (eV/Angst)\n"
    return header + FORCE_RULE + rows + FORCE_RULE + "    total drift:   0 0 0\n"


def plain_poscar(atoms: int) -> str:
    """A POSCAR without selective dynamics, so every atom counts."""
    return SLAB_POSCAR_HEAD + f"Ni\n{atoms}\nDirect\n" + "0 0 0\n" * atoms


@pytest.fixture(scope="module")
def outcar_outputs(tmp_path_factory: pytest.TempPathFactory) -> str:
    if not Path(str(REAL_OUTCAR)).is_file():
        pytest.skip("needs ASE's OUTCAR test data")
    poscar = tmp_path_factory.mktemp("ase-outcar") / "POSCAR"
    poscar.write_text(plain_poscar(ASE_OUTCAR_ATOMS))
    return run_skill_commands("vasp-outcar", {"OUTCAR": Path(str(REAL_OUTCAR)), "POSCAR": poscar})


@pytest.mark.parametrize("species_line", ["Ni\n", ""], ids=["vasp5", "vasp4"])
def test_the_largest_force_leaves_out_what_selective_dynamics_holds(
    tmp_path: Path, species_line: str
) -> None:
    poscar = tmp_path / "POSCAR"
    poscar.write_text(SLAB_POSCAR_HEAD + species_line + SLAB_POSCAR_ATOMS)
    outcar = tmp_path / "OUTCAR"
    outcar.write_text(force_block(FIRST_STEP_FORCES) + force_block(LAST_STEP_FORCES))
    outputs = run_skill_commands("vasp-outcar", {"OUTCAR": outcar, "POSCAR": poscar})
    assert "\n0.003\n" in outputs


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


@pytest.fixture(scope="module")
def record_check_outputs(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A task with one file as recorded, one edited after recording and one never recorded."""
    kitchen = tmp_path_factory.mktemp("storage") / ".kitchen"
    inputs = kitchen / "tasks" / "demo" / "attempts" / "1" / "inputs"
    inputs.mkdir(parents=True)
    recorded = {"INCAR": b"ENCUT = 520\n", "KPOINTS": b"Gamma\n"}
    for name, content in recorded.items():
        (inputs / name).write_bytes(content)
    entry = {
        "action": "record",
        "outputs": [
            {"path": f"tasks/demo/attempts/1/inputs/{name}", "sha256": sha256(content).hexdigest()}
            for name, content in recorded.items()
        ],
    }
    (kitchen / "tasks" / "demo" / "ledger.jsonl").write_text(json.dumps(entry) + "\n")
    (inputs / "KPOINTS").write_bytes(b"Monkhorst-Pack\n")
    (inputs / "POSCAR").write_bytes(b"Si\n")
    names = {".kitchen": kitchen, " TASK ": " demo ", ".agents/skills": SKILLS}
    return run_skill_commands("taster-review", names)


@pytest.mark.parametrize(
    "expected",
    [
        "ok tasks/demo/attempts/1/inputs/INCAR",
        "CHANGED tasks/demo/attempts/1/inputs/KPOINTS",
        "UNRECORDED tasks/demo/attempts/1/inputs/POSCAR",
    ],
)
def test_review_record_check_flags_edited_and_unrecorded_files(
    record_check_outputs: str, expected: str
) -> None:
    assert expected in record_check_outputs.splitlines()


def test_review_lists_every_playbook_rule(record_check_outputs: str) -> None:
    missing = [
        title for _, title, _ in playbook_rules() if f"### {title}" not in record_check_outputs
    ]
    assert missing == []
