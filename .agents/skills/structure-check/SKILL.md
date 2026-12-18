---
name: structure-check
description: Check a structure file before any engine (VASP, CP2K, LAMMPS, an ML potential) uses it - species and order, closest contacts, cell and volume, vacuum and image separation for slabs, molecules and defects, constraints, magnetic moments and symmetry. Use after fetching, building or converting a structure, and before writing inputs from it.
---

# Checking a structure before using it

Most wasted runs start from a structure that was wrong before the engine saw it: a unit mistake, a lost constraint, two atoms on top of each other, or a slab whose copies touch. Check the file you will actually hand to the engine, after every conversion.

## Get the facts

```sh
python scripts/check_structure.py STRUCTURE_FILE            # add --format vasp etc. if ASE cannot guess
```

The script needs ASE (and spglib for the space group). It prints one JSON object of facts and makes no decisions: formula, species in file order, cell, volume per atom, the closest pair (with the minimum-image convention) and its ratio to the sum of covalent radii, the widest empty gap along each cell vector, the space group, the number of constrained atoms, and the initial magnetic moments.

## Judge them

- **Species and order.** The formula is the one you meant, and the species order matches every per-species input (pseudopotential order, LAMMPS type mapping, per-species parameters).
- **Closest contacts.** A ratio below about 0.7 (flagged as `too_close`) almost always means wrong coordinates, wrong units (Bohr vs Å, fractional vs Cartesian) or overlapping copies. Hydrogen bonds and strongly bonded light atoms can sit lower; look before you dismiss it.
- **Volume per atom.** Compare it with the source record or a known phase. A factor of about 0.15 or 6.7 (≈ 0.529³ or its inverse) points to a Bohr/Å mix-up; a factor of the number of formula units points to a primitive/conventional mix-up.
- **Vacuum, for slabs, molecules and isolated defects.** The largest gap along the non-periodic direction is the vacuum. It must be enough that the property you want stops changing when it grows; 10–15 Å is a common start for slabs, and dipolar slabs need a dipole correction as well. For bulk crystals the gap is just the spacing between planes and means nothing.
- **Image separation, for defects and molecules in periodic cells.** The defect or molecule interacts with its copies one cell length away. Converge the property against the cell size, not only against a rule of thumb.
- **Constraints.** The number of fixed atoms is what you intended. Some conversions drop selective-dynamics flags without warning; check after every conversion.
- **Magnetic moments.** All zero means a non-magnetic start. If the system can be magnetic, set the moments deliberately, per atom, and say which ordering you start from.
- **Symmetry.** The space group is the one in the source record. A lower group means a distorted or noisy structure (sometimes intended); a higher one can mean a lost distortion or a wrong setting. If the group depends strongly on the tolerance, the coordinates are noisy.

Record what you checked and what you concluded in the task's notes. A fact the script cannot see (charge state, oxidation states, partial occupancies resolved from a disordered source) needs its own check against the source.
