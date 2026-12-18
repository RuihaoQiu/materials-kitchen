---
name: vasp-bands
description: Plan and accept a VASP band-structure or density-of-states calculation - the self-consistent step, the non-self-consistent step on a k-path or a dense mesh, smearing, band count, projections, and reading the gap and Fermi level correctly. Use when a task asks for bands, a DOS, projected DOS or a band gap from VASP.
---

# VASP band structures and densities of states

## The two-step workflow (semilocal functionals)

1. **Self-consistent run** on a uniform k-mesh, converged as for a static calculation, writing the charge density (`LCHARG = .TRUE.`).
2. **Non-self-consistent run** that reads that density (`ICHARG = 11`) and only diagonalises at new k-points: a path through the Brillouin zone for bands, or a denser uniform mesh for a DOS. In MK, make it a new attempt from the self-consistent one with `--use-remote vasp/CHGCAR=vasp/CHGCAR`, so the density is copied on the cluster at submit rather than downloaded and sent back. Check the copy where it lies with `mk remote-read TASK -- sha256sum vasp/CHGCAR` against the SHA-256 in the `submit` entry; don't collect a density only to checksum it.

Everything except the k-points, the band count and the output switches must be the same in step 2: structure, functional, U values, pseudopotentials, ENCUT, PREC, spin settings. A density from different settings gives a band structure that looks plausible and is wrong.

**Hybrid functionals and meta-GGAs** cannot use `ICHARG = 11` in the usual way. The common route is one self-consistent run whose KPOINTS file contains the uniform mesh plus the path points with zero weight. Plan for its cost: every zero-weight point is included in the calculation.

## Band structure

- **The path depends on the cell convention.** Path generators (Setyawan–Curtarolo, Hinuma/SeeK-path and others) assume a standardised cell. Use the path for the cell you actually run, or standardise the cell first and record which convention you used. A path for a different setting of the same structure labels the wrong points.
- **Band count.** Raise NBANDS when you need conduction bands; the default may give only a few above the gap.
- **Smearing.** Use Gaussian smearing with a small SIGMA in the path step. The tetrahedron method needs a uniform mesh and does not work on a path.

## Density of states

- **Denser mesh than the self-consistent step.** The DOS converges slower than the energy. Check that peaks do not move or split when the mesh grows.
- **Tetrahedron method** (`ISMEAR = -5`) gives a sharp DOS on a uniform mesh. With Gaussian smearing, SIGMA broadens every feature; state the width when you plot.
- **Energy grid.** Set the energy range and the number of points (NEDOS) so the region you care about has enough resolution.
- **Projections.** Projected DOS and band character need LORBIT. The projections onto atom-centred spheres are approximate and do not add up to the total; read them as character, not as charges.

## Reading the results

- **Fermi level.** Take it from the self-consistent run. In the non-self-consistent step it is recomputed from the new k-points only, which is wrong on a path and can be off on a sparse mesh.
- **Band gap.** Find the band edges from the eigenvalues over all k-points, and say whether the gap is direct or indirect and where the edges are. A path can miss the true edge if it lies off the path; check against the uniform mesh too. A gap read from a smeared DOS is not reliable.
- **Semilocal functionals underestimate gaps**, often by a large fraction. Say so when you report a PBE gap, and do not compare it with experiment as if it were a prediction.
- **Spin-polarised systems** have bands for each spin channel; report both. With spin–orbit coupling, the bands are no longer labelled by spin.
- **Read DOSCAR and EIGENVAL with the installed readers**, not a parser of your own (checked 2026-12-09 on the vb0-fcc-ni-dos and vb0-nio-ldau outputs, ASE 3.30 and pymatgen 2026.10.31):
  - `ase.calculators.vasp.VaspDos("DOSCAR", efermi=EF)` takes E_F from the self-consistent run. It gives `.energy` (already E − E_F), and `.dos` and `.integrated_dos` with one row per spin. `site_dos(atom, orbital)` gives the projections. With LORBIT 11 the orbital names are `s`, `py`, `pz`, `px`, `dxy`, `dyz`, `dz2`, `dxz` and `dx2`, with `+` or `-` for each spin when ISPIN = 2. There is no `d+`, so sum the five d orbitals yourself. Atoms are counted from 0, in POSCAR order.
  - `pymatgen.io.vasp.outputs.Eigenval("EIGENVAL")` gives `.eigenvalues[Spin.up]` (k, band, [energy, occupation]). `.eigenvalue_band_properties` gives the gap, CBM, VBM and whether the gap is direct, over both spins together. Report each spin's gap yourself when they differ.

- **DOSCAR's energy column is rounded** to three decimals (VASP 6.3). Before integrating on a fine grid, rebuild the energies from line 6 of the file, which gives EMAX, EMIN, NEDOS and E_F: E_i = EMIN + i·(EMAX − EMIN)/(NEDOS − 1). Integrating with the rounded column overcounted the electrons by 1.4 in vb0-ni100-dos.
- **Projections follow the cell's axes, not the crystal's.** VASP projects the d orbitals on the cell's x, y and z. In a surface cell whose x and y lie along cubic [110] directions, as in a p(1×1) fcc(100) slab, VASP's `dxy` is the cubic x²−y² (e_g) orbital and its `dx2-y2` the cubic xy (t2g) one (vb0-ni100-dos). Say which frame your orbital names are in.

## Acceptance

- Step 1 converged electronically (EDIFF reached, not NELM) and finished.
- Step 2 read the density from step 1 (check for the message that the charge density was read), and its settings match step 1 apart from k-points, bands and output.
- The Fermi level and gap are taken as above, and the DOS is converged in the mesh for the features you report.

[VASP wiki: ICHARG](https://www.vasp.at/wiki/index.php/ICHARG) · [Band-structure calculation](https://www.vasp.at/wiki/index.php/Band-structure_calculation_using_density-functional_theory) · [LORBIT](https://www.vasp.at/wiki/index.php/LORBIT) · [ISMEAR](https://www.vasp.at/wiki/index.php/ISMEAR)
