---
name: vasp-errors
description: Diagnose a VASP run that crashed, stalled, or finished with a result that cannot be trusted, and decide the single change to try next. Use when a VASP job ends without its timing footer, prints an error or warning box, hits NELM or NSW, or gives numbers that look wrong.
---

# Diagnosing a failed or suspect VASP run

## Workflow

1. **Classify the ending.** Look at three places: the end of the OUTCAR, the scheduler's stdout/stderr, and the OSZICAR.
   - No `General timing and accounting` at the end of the OUTCAR: VASP died. The cause is usually in stdout/stderr (a VASP error box, an MPI abort, `killed`, `oom`, or a time limit), not in the OUTCAR.
   - Timing footer present: VASP finished, but the run can still be wrong. Go to "Finished but wrong" below.
2. **Find the first problem, not the last.** A late error is often a symptom of an earlier warning: a `very small distance` warning, a symmetry warning, or an SCF loop that already ran to NELM. Read the warning boxes (`W    W    A    A    R    R    N    N`) in order.
3. **Look the message up** in [references/messages.md](references/messages.md). Match on the distinctive word (`ZBRENT`, `EDDDAV`, `BRMIX`, `ZPOTRF`, `SGRCON`, `PRICEL`, `TOO FEW BANDS`). The wording differs between VASP versions.
4. **Change one thing per new attempt**, and record the reason. Two changes at once leave you unable to say which one fixed it, or which one changed the physics.
5. **Prefer fixes that do not change the physics.** A different algorithm, a restart, or more bands are safe. A larger SIGMA, a different smearing method, switching symmetry off, or a looser EDIFF change the result or its precision; if you use one, say so in the report and check that the quantity you need did not move.

## Finished but wrong

None of these print an error. Check each one before accepting a run:

- **NSW reached:** the number of ionic steps equals NSW and there is no `reached required accuracy`. The relaxation did not finish.
- **NELM reached:** an electronic loop took exactly NELM steps without `aborting loop because EDIFF is reached` (VASP 6). Forces and energies from that ionic step are unconverged. In a relaxation, check the **last** ionic step in particular.
- **Large distance changes in one step:** the structure jumped, often because of a bad POTIM or a wrong starting geometry. Compare the CONTCAR with the POSCAR.
- **Magnetization:** a moment collapsed to zero or converged to an unintended ordering. A different starting MAGMOM can give a different state.
- **Smearing:** the gap between `TOTEN` and `energy without entropy` per atom is larger than the precision you need. SIGMA is too large for the method.
- **Basis:** ENCUT is below the largest ENMAX of the POTCARs, or a cell relaxation ran without enough cutoff margin, so Pulay stress biases the cell.
- **Species order:** the POTCAR order differs from the species line in the POSCAR. VASP does not check this; the energies are simply for the wrong elements.
- **Tetrahedron method (ISMEAR = -5) on a metal in a relaxation:** its forces and stress are not consistent with the energy. Use it for DOS and accurate total energies, not for relaxing metals.

## When SCF will not converge

Try these in order, one per attempt, and stop at the first one that works:

1. Check the input before the algorithm: closest atomic distances, the magnetic starting guess (MAGMOM length and values), the +U settings (one value per species; LMAXMIX = 4 for d and 6 for f elements), and the cell.
2. Start without an old WAVECAR or CHGCAR (a mismatched restart file can cause it).
3. Change the algorithm: ALGO = Normal (blocked Davidson), then ALGO = All.
4. Raise NELM, if the energy is still falling steadily rather than oscillating.
5. Damp the mixing when the energy oscillates: lower AMIX and BMIX. For magnetic systems, lower AMIX_MAG and BMIX_MAG as well.
6. For hard magnetic or +U cases, converge an easier state first (non-spin-polarized, or smaller U) and restart from its WAVECAR and CHGCAR.
7. Only then consider changes that alter the physics, such as larger smearing for a metal, and report them.

Sources: the VASP wiki pages for each tag and error, and the [VASP forum](https://www.vasp.at/forum/). The idea of a message → cause → fix table came from the AICC VASP skill (CC BY-NC 4.0); this text is written independently.
