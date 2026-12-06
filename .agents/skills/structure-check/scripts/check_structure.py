"""Report facts about a structure file that should be checked before any engine sees it.

Usage: python check_structure.py STRUCTURE_FILE [--format ASE_FORMAT]

Prints one JSON object. Needs ASE and NumPy; uses spglib for the space group when installed.
It reports facts and flags; it does not decide whether the structure is right.
"""

import argparse
import json

import numpy as np
from ase import Atoms
from ase.data import covalent_radii
from ase.io import read

CLOSE_CONTACT_RATIO = 0.7  # closest distance / sum of covalent radii below this is flagged
SYMPREC_ANGSTROM = 1e-3


def closest_pair(atoms: Atoms) -> dict | None:
    if len(atoms) < 2:
        return None
    distances = atoms.get_all_distances(mic=True)
    np.fill_diagonal(distances, np.inf)
    i, j = np.unravel_index(distances.argmin(), distances.shape)
    radii = covalent_radii[atoms.numbers[i]] + covalent_radii[atoms.numbers[j]]
    ratio = distances[i, j] / radii
    return {
        "atoms": [int(i), int(j)],
        "symbols": [atoms[i].symbol, atoms[j].symbol],
        "distance_A": round(float(distances[i, j]), 4),
        "ratio_to_covalent_sum": round(float(ratio), 3),
        "too_close": bool(ratio < CLOSE_CONTACT_RATIO),
    }


def largest_gaps(atoms: Atoms) -> list[float]:
    """Widest empty slab along each cell vector, in Angstrom (vacuum for slabs and molecules)."""
    heights = atoms.cell.volume / np.linalg.norm(
        np.cross(atoms.cell[[1, 2, 0]], atoms.cell[[2, 0, 1]]), axis=1
    )
    scaled = atoms.get_scaled_positions(wrap=True)
    gaps = []
    for axis in range(3):
        values = np.sort(scaled[:, axis])
        steps = np.diff(np.append(values, values[0] + 1.0))
        gaps.append(round(float(steps.max() * heights[axis]), 3))
    return gaps


def space_group(atoms: Atoms) -> str | None:
    try:
        import spglib
    except ImportError:
        return None
    cell = (atoms.cell[:], atoms.get_scaled_positions(), atoms.numbers)
    return spglib.get_spacegroup(cell, symprec=SYMPREC_ANGSTROM)


def describe(atoms: Atoms) -> dict:
    constrained = sorted({int(i) for c in atoms.constraints for i in c.get_indices()})
    return {
        "formula": atoms.get_chemical_formula(mode="hill"),
        "species_in_file_order": list(dict.fromkeys(atoms.get_chemical_symbols())),
        "natoms": len(atoms),
        "pbc": atoms.pbc.tolist(),
        "cell_lengths_angles": np.round(atoms.cell.cellpar(), 4).tolist(),
        "volume_per_atom_A3": round(atoms.get_volume() / len(atoms), 3),
        "closest_pair": closest_pair(atoms),
        "largest_gap_along_each_cell_vector_A": largest_gaps(atoms),
        "space_group": space_group(atoms),
        "constrained_atoms": len(constrained),
        "initial_magnetic_moments": atoms.get_initial_magnetic_moments().round(3).tolist(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("structure")
    parser.add_argument("--format", default=None, help="ASE format name if not guessed")
    arguments = parser.parse_args()
    atoms = read(arguments.structure, format=arguments.format)
    print(json.dumps(describe(atoms), indent=1))


if __name__ == "__main__":
    main()
