---
name: equation-of-state
description: Plan an energy-volume (E(V)) scan and fit an equation of state to get the equilibrium volume or lattice constant, bulk modulus and its pressure derivative - with DFT or an ML potential. Use when a task needs B0, an E(V) curve, a lattice constant checked against a fit, or a comparison of equilibrium volumes between methods.
---

# Equation of state from an E(V) scan

## Plan the scan

- **Points and range.** At least 7 volumes, spread evenly, covering roughly ±5–10 % in volume (about ±2–3 % in lattice constant) around the expected minimum. The minimum must lie well inside the range. A narrow range makes B0' meaningless; a wide one leaves the region where the fitted forms are accurate.
- **Relax what the volume does not fix.** At each volume, relax the atomic positions and, for non-cubic cells, the cell shape at constant volume (VASP `ISIF = 4`; in ASE a cell filter with constant volume). For a cubic cell whose atoms sit on symmetry-fixed positions, nothing needs relaxing. Scaling a non-cubic cell isotropically without relaxing gives a biased minimum and B0.
- **Basis (plane-wave codes).** The energies at different volumes must be comparable. Use a static calculation at each volume (each with its own basis) and an ENCUT well converged for stress, or a high cutoff if you relax at each volume. A Pulay error that varies with volume shifts V0 and B0.
- **k-points.** Use the same k-point density at every volume. The bulk modulus usually needs a denser mesh than the energy does.
- **Same everything else.** Functional, pseudopotentials, smearing and spin settings are fixed across the scan.

## Fit

```sh
python scripts/fit_eos.py POINTS_FILE        # volume (A^3) and energy (eV) first; later columns are skipped
```

The script fits Birch–Murnaghan, Vinet and Murnaghan forms with ASE and prints V0, E0, B0 (GPa), B0' and the RMS residual for each, the spread between the forms, and warnings when the scan does not bracket the minimum. It needs ASE and NumPy.

## Judge the fit

- **Bracketing.** The lowest energy point is not at either end, and V0 lies well inside the range. Otherwise extend the scan.
- **Residuals.** An RMS residual that is large compared with your energy precision, or a systematic pattern in the residuals, points to noisy points (unconverged electrons or relaxations) or a range that is too wide.
- **Agreement between forms.** When V0 and B0 differ between Birch–Murnaghan and Vinet by more than your target precision, the result depends on the form; narrow the range around the minimum or add points.
- **Self-consistency.** V0 from the fit should match the volume of a full relaxation with the same settings. A mismatch means the relaxation stopped early, the stress threshold was loose, or Pulay stress biased one of them.
- **B0' is fragile.** It depends strongly on the range and on noise. Report it with that caveat, and do not compare B0' between methods from narrow scans.
- **Uncertainty from convergence.** The spread between forms is only the fit's part. For the settings' part, take the pressure change ΔP at the fitted volume between your settings and tighter ones (denser k-mesh, higher ENCUT) and convert it: ΔV/V ≈ ΔP/B0, so δa ≈ a·ΔP/(3·B0) for a cubic cell. For B0, refit the scan at the tighter setting if you can afford it, or say the B0 uncertainty is not established.
- **Units and normalisation.** Fit energies and volumes for the same cell. ASE returns B0 in eV/Å³; 1 eV/Å³ = 160.2177 GPa. Say whether V0 and E0 are per cell, per atom or per formula unit.

## Report

V0 (and the lattice constant derived from it), E0, B0 in GPa and B0', the form used, the volume range and number of points, the spread between forms, and what was relaxed at each volume.

The fitting traps follow in part the `mat-equation-of-state` skill of [AtomisticSkills](https://github.com/learningmatter-mit/AtomisticSkills) (MIT); the text and script here are written independently.
