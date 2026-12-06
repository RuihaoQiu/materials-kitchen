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

[VASP wiki: IBRION](https://www.vasp.at/wiki/index.php/IBRION) · [ISMEAR](https://www.vasp.at/wiki/index.php/ISMEAR) · [Pulay stress](https://www.vasp.at/wiki/index.php/Pulay_stress)
