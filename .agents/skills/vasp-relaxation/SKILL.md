---
name: vasp-relaxation
description: Checklist for preparing and accepting a VASP structural relaxation - what to relax (ISIF), the optimizer, stopping criteria, Pulay stress and restarts, smearing, symmetry and spin, plus the acceptance criteria to write before running. Use when choosing relaxation settings or checking them before handing inputs to the owner.
---

# VASP relaxation checklist

Work through each section, decide, and record every choice as a row in the task's `decisions.md`. This checklist names the questions; the answers are yours.

## 1. What may change: ISIF

| ISIF | Ions | Cell shape | Cell volume | Typical use |
| --- | --- | --- | --- | --- |
| 2 | yes | no | no | Surfaces, defects and molecules in a fixed cell |
| 3 | yes | yes | yes | Bulk equilibrium structure |
| 4 | yes | yes | no | Shape at a chosen volume, for example an E(V) curve |
| 7 | no | no | yes | Volume only |

For ISIF 3, 4 or 7 the cell changes, so read section 4 on Pulay stress.

## 2. Optimizer: IBRION, NSW, POTIM

- `IBRION = 2` (conjugate gradient) is robust far from the minimum.
- `IBRION = 1` (quasi-Newton) is efficient close to the minimum but needs accurate forces, so use a tight EDIFF.
- `IBRION = 3` (damped MD) can help when the other two struggle; set POTIM with care.
- `NSW` caps the number of ionic steps. Reaching it means the relaxation did **not** finish.

## 3. Stopping criteria: EDIFFG and EDIFF

- `EDIFFG > 0` stops on the energy change between ionic steps. `EDIFFG < 0` stops when every force is below |EDIFFG| (eV/Å).
- **The force criterion says nothing about the stress.** VASP's EDIFFG documentation describes the negative criterion in terms of forces only. With ISIF 3, 4 or 7, check the final stress in the OUTCAR yourself (section 7) and put a stress threshold in the acceptance criteria.
- **When symmetry makes every force zero** (for example diamond Si, fcc metals, rocksalt), a negative EDIFFG is met before the first step, so a cell relaxation can stop with the cell unchanged and still report `reached required accuracy`. Use a positive (energy) EDIFFG for such cells, require more than one ionic step, and check that the stress actually fell. (Caught by the taster in task `si-lattice-pbe`, 2026-12-06: the fixed run moved the volume by 1.4 %.)
- Make EDIFF much tighter than the forces you need. Noisy forces stall the optimizer: around 1E-6 or tighter for forces of about 0.01 eV/Å, tighter again for shallow energy landscapes.

## 4. Basis and Pulay stress (cell relaxations)

- At fixed ENCUT, the number of plane waves is set for the starting cell. As the volume changes, this causes an artificial stress (Pulay stress), usually making the cell too small.
- For volume changes, the ISIF documentation recommends `ENCUT = 1.3 × max(ENMAX)` over the POTCARs, with `PREC = High`. A higher ENCUT reduces the Pulay stress further.
- A restart resets the basis to the current cell. Restarting from CONTCAR with the same settings (a new attempt) therefore shows whether the volume still moves. Plan one restart, and compare the volumes. In MK the restart is `mk attempt new TASK --change ... --reason ... --use vasp/POSCAR=vasp/CONTCAR` after collecting the CONTCAR.

## 5. Electronic occupation: ISMEAR and SIGMA

- **Insulators and semiconductors:** Gaussian smearing (`ISMEAR = 0`) with a small SIGMA is the usual choice. Avoid `ISMEAR > 0`: VASP warns that Methfessel–Paxton can give erroneous results for insulators.
- **Metals:** Methfessel–Paxton (`ISMEAR = 1` or `2`) is common for relaxations. Choose SIGMA so the smearing entropy term stays small per atom; compare `energy without entropy` with `TOTEN` in the OUTCAR.
- For these and the tetrahedron methods (`ISMEAR = -4`, `-5`), follow the smearing guide linked from the ISMEAR page, and record which recommendation you used as evidence in `decisions.md`.

## 6. Symmetry, spin and other traps

- VASP keeps the symmetry of the starting structure. If the true minimum may have lower symmetry, displace atoms slightly or set `ISYM = 0`, and record why.
- For magnetic systems, use `ISPIN = 2` with a starting MAGMOM per atom, and check the final magnetization. A different starting MAGMOM can lead to a different local minimum.
- `LREAL = .FALSE.` is exact and cheap for small cells; `LREAL = Auto` speeds up large ones (roughly above 20 atoms) at a small accuracy cost.
- Converge the k-point mesh, and ENCUT, for the property you need, not just for the energy. Stresses usually need more than energies.

## 7. Acceptance criteria (write these in plan.md before running)

State numbers for each. Check them afterwards with the `vasp-outcar` skill:

- Every electronic loop ended with `aborting loop because EDIFF is reached` (VASP 6), or its last energy change is below EDIFF (VASP 5).
- `reached required accuracy` appears, and NSW was not reached.
- The largest force in the last step is below |EDIFFG|.
- For ISIF 3, 4 or 7: every stress component (`in kB`) is within your threshold, for example ±0.5–1 kB.
- For ISIF 3, 4 or 7: after a restart from CONTCAR, the volume changes by less than your threshold, for example 0.1–0.5 %.
- For spin-polarized runs: the final magnetization is the state you intended.

## 8. Before handing the inputs to the owner

- [ ] INCAR, KPOINTS, POSCAR and POTCAR.spec agree on the species and their order.
- [ ] MAGMOM has one value per atom (or uses `N*value` counts that add up to the number of atoms).
- [ ] With +U: LDAUL, LDAUU and LDAUJ have one value per species, in POSCAR order, and LMAXMIX is 4 for d elements or 6 for f elements.
- [ ] Not `ISMEAR = -5` for a metal: its forces and stress are not consistent with the energy.
- [ ] Selective-dynamics flags, if any, survived every file conversion, and fix the atoms you meant.
- [ ] Each setting has a row in `decisions.md`, with evidence or marked "unverified".
- [ ] `plan.md` has acceptance criteria with numbers, and plans the restart if the cell can change.
- [ ] Every file you wrote is recorded with `mk attempt record`.
- [ ] `report.md` says what was checked and what was not.

[VASP wiki: ISIF](https://www.vasp.at/wiki/index.php/ISIF) · [IBRION](https://www.vasp.at/wiki/index.php/IBRION) · [EDIFFG](https://www.vasp.at/wiki/index.php/EDIFFG) · [ISMEAR](https://www.vasp.at/wiki/index.php/ISMEAR) · [Pulay stress](https://www.vasp.at/wiki/index.php/Pulay_stress)
