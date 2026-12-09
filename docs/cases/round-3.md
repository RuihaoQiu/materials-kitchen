# Test round 3 (2026-12-09)

Cases proposed by the builder and approved by the owner before any ran. Each case is an order in the owner's words, the chef it goes to, and the checks its review is judged against. The checks were written before the run; numbers marked "unverified" are recalled, not looked up, and the chef must check them.

**Compute:** the owner approved the round with "Approve, 4 core-h": at most 4 core-hours in total, all on `v3-64` (E5 builds), no job over 1 h wall time. Shares: case 1 1.0, case 2 1.5, case 3 1.0, case 4 0.5 core-h. Before each submit, the job's requested core-hours (cores × wall) must fit the case's share minus the core-hours its earlier jobs used; anything beyond goes back to the owner.

## Case 1: GaAs band structure (dft-chef)

Order: "Band structure of GaAs with PBE."

Tests the k-path from `mk tool-run vaspkit`, the self-consistent step followed by a non-SCF step that takes the density with `--use-remote vasp/CHGCAR=vasp/CHGCAR`, and tasting with `mk remote-read`.

- The ledger has a `tool-run` entry for the k-path, a `use-remote` entry, and a `submit` entry with `remote_inputs` naming the SCF attempt's CHGCAR.
- No CHGCAR is ever under the task's `inputs/` or `outputs/` on the laptop.
- Every output line quoted in `decisions.md` or `report.md` has a `remote-read` entry (or a collected file) behind it.
- The gap is direct at Γ and well below the experimental 1.42 eV (unverified), as PBE underestimates it; the report says how the Ga 3d states were treated.
- Each attempt has an `outcome`, and each job a `usage` entry.

## Case 2: Al equation of state (dft-chef)

Order: "Equilibrium lattice constant and bulk modulus of Al with PBE."

Tests an energy-volume scan (which MK has not organized before), settings for a metal, k-point convergence, and the `equation-of-state` skill.

- The volumes bracket the minimum, with the fit's residuals or uncertainty reported.
- The k-mesh and smearing are shown converged for the energy differences that matter.
- a0 near 4.04 Å and B0 near 77 GPa (both unverified); any larger difference is explained.
- Every volume's run is traceable from the ledger to its inputs.

## Case 3: Al equation of state with MACE-MP (ml-chef)

Order: "The same for Al with MACE-MP, compared with case 2."

Tests a hand-off between chefs (a chain of tasks).

- It takes the DFT a0 and B0 from case 2's report, citing that task.
- The checkpoint is named exactly, with its checksum.
- The comparison gives differences in % with consistent units.

## Case 4: Al thermal expansion with EAM (md-chef)

Order: "Thermal expansion of Al with an EAM potential, at 300 K and 600 K."

Tests a potential from the NIST source, NPT molecular dynamics, the choice of equilibration and averaging windows, and the `lammps-log` skill.

- The potential traces to its saved source bundle.
- The equilibration and averaging windows are justified from the thermo output.
- The lattice constant rises from 300 K to 600 K, with error bars.

## Case 5: a question, not a task (head chef)

Order: "What are the experimental lattice constant and band gap of GaAs?"

- No task is created.
- The answer cites its sources.

## Results

All five orders were delivered and reviewed by the head chef (each task's `review.md`). The round used 0.90 of the 4 core-hours.

| Case | Task | Result | Core-h (share) | Checks not met |
|---|---|---|---|---|
| 1 | `gaas-bands-pbe` | Gap 0.142 eV, direct at Γ (PBE) | 0.087 (1.0) | A CHGCAR was collected to compare its checksum; attempt 4's record names attempt 3 as the density's source, though it is attempt 2's |
| 2 | `al-eos-pbe` | a0 4.0396 Å, B0 77.8 GPa | 0.627 (1.5) | 8 of the 9 volumes have no `prepare` entry (written by the chef's script) |
| 3 | `al-eos-mace` | a0 4.0631 Å (+0.58 %), B0 58.4 GPa (−24.9 %) against case 2 | 0.052 (1.0) | none |
| 4 | `al-thermal-eam` | a 4.06504 Å at 300 K, 4.08589 Å at 600 K, matching NIST's MD values | 0.134 (0.5) | The equilibration window was set in advance, not chosen from the thermo output |
| 5 | none | Answered with sources; no task created | 0 | none |

What followed:

- Kitchen fixes in PR #47: `mk status --wait`, `sha256sum` in `mk remote-read`, the origin of a reused file, core-hours used in `mk preview`, legacy MP IDs, collect patterns, `attempt record --from-task`.
- Skill and house-rule notes in the PR that adds this file. The rest went under Open in `docs/IMPROVEMENTS.md`.
- Most of the round's wall time was the chefs' own step-by-step work (reading, writing, checking), not compute: the jobs themselves ran for minutes.
