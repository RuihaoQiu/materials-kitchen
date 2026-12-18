"""Format checks on VASP inputs before a job is sent: a file VASP cannot read wastes a job."""

from pathlib import Path

import pytest

from materials_kitchen import vasp_inputs

POSCAR = """GaAs
1.0
0 2.83 2.83
2.83 0 2.83
2.83 2.83 0
Ga As
1 1
Direct
0 0 0
0.25 0.25 0.25
"""
AUTOMATIC = "GaAs\n0\nGamma\n12 12 12\n0 0 0\n"
LINE_MODE = "path\n40\nLine-mode\nreciprocal\n0 0 0 ! G\n0.5 0 0.5 ! X\n"
EXPLICIT = "list\n2\nReciprocal\n0 0 0 1\n0.5 0 0 1\n"
FULLY_AUTOMATIC = "auto\n0\nAuto\n30\n"


def problems(tmp_path: Path, **files: str) -> list[str]:
    folder = tmp_path / "vasp"
    folder.mkdir(exist_ok=True)
    defaults = {"INCAR": "ENCUT = 520\n", "POSCAR": POSCAR, "POTCAR.spec": "Ga_d\nAs\n"}
    for name, text in (defaults | files).items():
        if text is not None:
            (folder / name.replace("_spec", ".spec")).write_text(text)
    return vasp_inputs.format_problems(tmp_path)


@pytest.mark.parametrize("kpoints", [AUTOMATIC, LINE_MODE, EXPLICIT, FULLY_AUTOMATIC, None])
def test_inputs_vasp_reads_raise_nothing(tmp_path: Path, kpoints: str | None) -> None:
    assert problems(tmp_path, KPOINTS=kpoints) == []


def test_a_second_comment_line_in_kpoints_is_found(tmp_path: Path) -> None:
    # gaas-bands-pbe attempt 1: VASP stopped with "Error reading KPOINTS file ... line: 2".
    kpoints = "GaAs\nGamma-centred 12x12x12\n0\nGamma\n12 12 12\n0 0 0\n"
    assert problems(tmp_path, KPOINTS=kpoints) == [
        "vasp/KPOINTS line 2 must be the number of k-points (0 for a generated mesh)"
    ]


@pytest.mark.parametrize(
    "kpoints",
    ["m\n0\nMonkhorst\n12 12\n", "m\n0\nGamma\n4 4 x\n", "e\n3\nk\n0 0 0 1\n"],
    ids=["two-divisions", "unreadable-division", "too-few-points"],
)
def test_other_kpoints_mistakes_are_found(tmp_path: Path, kpoints: str) -> None:
    assert len(problems(tmp_path, KPOINTS=kpoints)) == 1


def test_potcar_spec_in_another_order_than_the_poscar_is_found(tmp_path: Path) -> None:
    assert problems(tmp_path, POTCAR_spec="As\nGa_d\n") == [
        "vasp/POTCAR.spec lists As, Ga_d but the POSCAR's species are Ga, As"
    ]


def test_poscar_with_fewer_positions_than_atoms_is_found(tmp_path: Path) -> None:
    assert problems(tmp_path, POSCAR=POSCAR.rsplit("0.25", 1)[0]) == [
        "vasp/POSCAR has 1 position lines for 2 atoms"
    ]


def test_incar_line_without_an_equals_sign_is_found(tmp_path: Path) -> None:
    incar = "# comment\nENCUT = 520; ISMEAR = 0\nEDIFF 1E-6\nMAGMOM = 2*1.0 \\\n  2*0.0\n"
    assert problems(tmp_path, INCAR=incar) == ["vasp/INCAR line 3 has no '=': EDIFF 1E-6"]
