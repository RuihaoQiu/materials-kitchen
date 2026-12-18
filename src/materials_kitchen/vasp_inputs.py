"""Format checks on VASP inputs: whether VASP can read them, not whether the settings are good.

Each folder of an attempt's inputs that holds VASP files is checked on its own.
"""

from pathlib import Path

VASP_FILES = ("INCAR", "KPOINTS", "POSCAR")
SPEC = "POTCAR.spec"
CONTINUED = "\\"
# VASP reads only the first letter of KPOINTS line 3. With line 2 at 0, "A" gives a length
# (Auto) and any other letter a mesh; with line 2 above 0, "L" is a path and any other a list.
AUTO_STYLE = "a"
LINE_MODE = "l"
MESH_DIVISIONS = 3


def format_problems(inputs: Path) -> list[str]:
    """Every problem found, each naming the file (relative to the inputs) and the line."""
    folders = sorted({path.parent for name in VASP_FILES for path in inputs.rglob(name)})
    found = []
    for folder in folders:
        where = folder.relative_to(inputs)
        found += [f"{where / 'INCAR'} {p}" for p in _incar(folder / "INCAR")]
        found += [f"{where / 'KPOINTS'} {p}" for p in _kpoints(folder / "KPOINTS")]
        found += [f"{where / 'POSCAR'} {p}" for p in _poscar(folder / "POSCAR")]
        found += [f"{where / SPEC} {p}" for p in _spec(folder / SPEC, folder / "POSCAR")]
    return found


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []


def _incar(path: Path) -> list[str]:
    found, continued = [], False
    for number, line in enumerate(_lines(path), start=1):
        text = line.split("#")[0].split("!")[0].strip()
        if text and not continued:
            found += [
                f"line {number} has no '=': {line.strip()}"
                for statement in text.split(";")
                if statement.strip() and "=" not in statement
            ][:1]
        continued = text.endswith(CONTINUED)
    return found


def _kpoints(path: Path) -> list[str]:
    lines = _lines(path)
    if not lines:
        return []
    words = [line.split() for line in lines] + [[]] * 4
    if len(words[1]) != 1 or not words[1][0].isdigit():
        return ["line 2 must be the number of k-points (0 for a generated mesh)"]
    count, style = int(words[1][0]), (words[2] or [" "])[0][0].lower()
    if count == 0:
        return _generated(style, words[3])
    if style == LINE_MODE:
        return []
    points = [line for line in words[3:] if len(line) >= 4]
    return [] if len(points) >= count else [f"lists {len(points)} of its {count} k-points"]


def _generated(style: str, divisions: list[str]) -> list[str]:
    if style == AUTO_STYLE:
        return []
    if len(divisions) < MESH_DIVISIONS or not all(d.isdigit() for d in divisions[:3]):
        return ["line 4 must give three whole numbers of divisions"]
    return []


def _poscar(path: Path) -> list[str]:
    lines = _lines(path)
    if not lines:
        return []
    _, counts = _species_and_counts(lines)
    if counts is None:
        return ["has no line of atom counts after the lattice vectors"]
    start = lines.index(counts) + 2
    if start - 1 < len(lines) and lines[start - 1].strip()[:1].lower() == "s":
        start += 1
    atoms = sum(int(count) for count in counts.split())
    positions = [line for line in lines[start : start + atoms] if len(line.split()) >= 3]
    return (
        []
        if len(positions) == atoms
        else [f"has {len(positions)} position lines for {atoms} atoms"]
    )


def _species_and_counts(lines: list[str]) -> tuple[list[str], str | None]:
    """The species names (VASP 5 form) and the counts line, or None for a file without counts."""
    for index in (5, 6):
        words = lines[index].split() if index < len(lines) else []
        if words and all(word.isdigit() for word in words):
            names = lines[5].split() if index == 6 else []
            return names, lines[index]
    return [], None


def _spec(spec: Path, poscar: Path) -> list[str]:
    listed = [line.strip() for line in _lines(spec) if line.strip()]
    species, _ = _species_and_counts(_lines(poscar))
    if not listed or not species:
        return []
    elements = [name.split("_")[0].split(".")[0] for name in listed]
    if elements == species:
        return []
    return [f"lists {', '.join(listed)} but the POSCAR's species are {', '.join(species)}"]
