---
name: vasp-static
description: Plan and accept a VASP static (single-point) calculation - final energies, forces and stress of a fixed structure, or the self-consistent charge density for a later band-structure or DOS run. Use when a task needs reliable energies of given structures, energy differences between them, or a density to start from.
---

# VASP static calculations

A static run keeps the ions and cell fixed (`IBRION = -1`, `NSW = 0`) and converges the electrons once. It is cheap, but its numbers are only as comparable as its settings.

## When a static run is needed

- **After a cell relaxation.** The relaxation's last energy was computed with the plane-wave basis of the *starting* cell. A static run on the final structure uses a basis set up for that cell, so the energy and stress are free of the Pulay error left in the relaxation. Report the static energy, not the relaxation's last one.
- **For energy differences** (formation, defect, adsorption, phase stability). Every structure in the difference gets a static run with the same settings.
- **As step one of a band-structure or DOS calculation**, to write the charge density.
- **For convergence tests**, where only ENCUT or the k-mesh changes between runs.

## Settings that must match across every run you compare

Functional and its parameters (including U values and the species they apply to), pseudopotential files, ENCUT, PREC, the k-point density (not the mesh: scale the mesh with the cell), smearing method and width, spin treatment, and the VASP version if possible. Write them once in the task's notes and check each run against them.

## Choices to make

- **Tighter electrons than for a relaxation.** EDIFF of 1E-6 or below; tighter when energy differences are small.
- **Smearing.** For accurate total energies of insulators and semiconductors, the tetrahedron method with Blöchl corrections (`ISMEAR = -5`) is a good choice on a dense enough mesh. For metals it gives good energies too, but its forces and stress are not variational, so do not use the forces from it. Gaussian smearing (`ISMEAR = 0`) with a small SIGMA works everywhere and is safe when you need forces.
- **Spin.** Start magnetic systems from the intended moments, and check the final moments match the state you meant.
- **Output for later steps.** Write the charge density (`LCHARG = .TRUE.`) when a band or DOS run follows. Write the wavefunctions only if a later step reads them; they are large.

## Acceptance

- The electronic loop ended by reaching EDIFF (`aborting loop because EDIFF is reached` in VASP 6), not by reaching NELM.
- The run finished (the timing footer is present).
- The settings match the list above for every run in the comparison.
- For a static after a relaxation: the stress is small and the forces are below the relaxation's threshold. A large stress means the relaxation was not converged in the basis, and the cell should be relaxed again.
- For magnetic systems: the final moments are the intended state.

## Rules from experience

Each rule was learned from a finished task. The fields are explained in `docs/PLAYBOOK.md`.

### Use `energy without entropy` when a degenerate level stays partly filled

- **Applies when:** an isolated atom or a symmetric molecule whose highest level is degenerate and holds a fraction of an electron per orbital, at any smearing width.
- **Do:** report `energy  without entropy`, not `energy(sigma->0)`.
- **Why:** with Gaussian smearing, `energy(sigma->0)` is the mean of the free energy and the energy without entropy, which is right only when the entropy term grows as SIGMA squared. With fixed fractional occupations it grows linearly, so the printed value depends on SIGMA.
- **Check:** the report names the energy it used and gives the occupations of the highest level.
- **Evidence:** `vb0-o-atom` (VASP 6.3.0, PBE, spin-restricted O atom, `ISMEAR = 0`). From SIGMA 0.001 to 0.2 eV the energy without entropy stayed at -0.0119 eV, while `energy(sigma->0)` moved from -0.0127 to -0.1662 eV.
- **Origin:** benchmark (VASPBench v0)

### A met EDIFF and the expected moment do not prove the ground state of an open shell

- **Applies when:** a spin-polarised atom or molecule with a partly filled shell. Solids with several self-consistent solutions (for example with DFT+U) may behave the same; unverified.
- **Do:** read the occupations of the open shell. If they are fractions where the ground state has integers, start again from the wavefunctions of a broken-symmetry solution, or from another start, and keep the lowest energy.
- **Why:** VASP can meet EDIFF on a solution that keeps too much symmetry. Its moment is the same as the ground state's, so only the occupations and the energy tell them apart.
- **Check:** the report gives the open-shell occupations, and the energy of at least two different starts.
- **Evidence:** `vb0-o-atom` and `vb0-o-atom-lowsym` (VASP 6.3.0, PBE, O atom, 2.00 µB in every run). Down-spin p occupations of 1/3, 1/3, 1/3 gave -1.532 eV and 1/2, 1/2, 0 gave -1.649 eV, against -1.905 eV for 1, 0, 0. In `vb0-o-atom-lowsym`, five of thirteen first runs met EDIFF on one of the higher two.
- **Origin:** benchmark (VASPBench v0)

### Compare spin directions on one k-point list

- **Applies when:** energies with spin-orbit coupling are compared between spin directions (magnetic anisotropy), at the µeV to meV scale.
- **Do:** turn symmetry off, or give every direction the same k-point list and check one direction against a symmetry-off run.
- **Why:** each spin direction keeps a different set of symmetry operations, so VASP reduces the same mesh to a different list for each. The difference between the lists is as large as the energies being compared.
- **Check:** the number of k-points (`NKPTS` in the OUTCAR) is the same in every run of the comparison.
- **Evidence:** `vb0-nio-soc` (VASP 6.3.0, NiO, six spin directions). The [111] run on its own symmetry-reduced list was 155 µeV (8×8×8) and 170 µeV (6×6×6) below the same direction on the common list, while every convergence check passed. With symmetry off it was 1.1 µeV from the common list.
- **Origin:** benchmark (VASPBench v0)

[VASP wiki: IBRION](https://www.vasp.at/wiki/index.php/IBRION) · [ISMEAR](https://www.vasp.at/wiki/index.php/ISMEAR) · [Pulay stress](https://www.vasp.at/wiki/index.php/Pulay_stress)
