---
name: ase-log
description: Read the logs of ASE relaxations and molecular dynamics driven by a machine-learning potential (MACE, CHGNet, SevenNet) - the optimizer log, the MDLogger log and the job's stderr - with grep and awk, and write run scripts that print what the logs cannot show. Use when tasting an MLIP run, or before writing its script.
---

# Reading ASE optimizer and MD logs

An MLIP run in MK is a Python script you write, using ASE with the model as its calculator. ASE writes two kinds of log: the optimizer's (`BFGS(..., logfile=...)`) and the MD logger's (`MDLogger`). They show progress but not the verdict, so your script must print the rest (see the last section).

These commands are for a Linux shell, as on the cluster. Run the `grep`, `tail`, `head` and `wc` ones through `mk remote-read TASK -- ...` (paths from the run folder), which records each read in the ledger; the `awk` ones need a collected copy or a shell on the cluster. Replace `relax.log` and `md.log` with the names your script used.

## Optimizer log

Each line is one step: optimizer name, step, wall-clock time, energy (eV) and `fmax` (eV/Å). ASE appends to an existing log, so one file can hold several runs, each starting with its own header.

**Last step of each run, and whether its fmax is below your target.** Set `fmax` to the value passed to `run()`. The log says nothing when the run stops at its `steps` limit, so a last fmax above the target means it did not converge.

```sh
awk -v fmax=0.01 '/^ *Step /{n++; next}
  $1 ~ /:$/ {last[n]=$0; f[n]=$NF}
  END {for (i=1;i<=n;i++) print "run " i ": " last[i] "  -> " (f[i] < fmax ? "below" : "NOT below") " fmax " fmax}' relax.log
```

**With a cell filter, fmax is not the largest atomic force.** `FrechetCellFilter` (and the other cell filters) adds the cell's degrees of freedom to the optimizer, so the logged fmax also includes the stress, scaled by the cell factor (by default the number of atoms). A small fmax therefore bounds both only roughly (the rule under "Rules from experience" says how far off it can be), and says neither the force nor the stress on its own. Print both from the relaxed atoms (last section) and check them against your acceptance criteria separately.

## MD log

The header names the columns, by default `Time[ps]`, `Etot[eV]`, `Epot[eV]`, `Ekin[eV]` and `T[K]`. With `peratom=True` the energies are per atom; with `stress=True` six stress columns follow (GPa).

**Mean, spread and drift of one column.** Set `col` to a header name and `from` to the first time (ps) to include, so the window skips equilibration.

```sh
awk -v col='T[K]' -v from=0 '/^Time/{c=0; for (i=1;i<=NF;i++) if ($i==col) c=i; next}
  c && $1+0 >= from {n++; s+=$c; ss+=$c*$c; if (n==1) first=$c; last=$c}
  END {m=s/n; print col, "mean", m, "std", sqrt(ss/n-m*m), "first", first, "last", last, "n", n}' md.log
```

For energy conservation in NVE, run it with `col='Etot[eV]'` and compare the change from first to last with the spread. In NVT or NPT, `Etot` is not conserved, and the logger has no column for the thermostat's energy.

## Job stderr

PyTorch, e3nn and the model packages print many `UserWarning`, `FutureWarning` and `DeprecationWarning` lines on stderr: read them once per new runtime, and record any that bear on the result (for example a model loaded in a different precision). A `Traceback` means the script failed; its last line names the error. On the cluster, `grep -n Traceback` and `grep -c Warning` on the job's stderr file find these quickly.

## Make the script print the verdict

The logs cannot tell you which model, which versions, or whether the run converged. Write the script so its output answers these, as task `si-mlip-check` does:

- the model file's path and sha256, and the versions of Python, PyTorch, the model package and ASE;
- the return value of `optimizer.run(...)` (`True` if fmax was reached) and the number of steps;
- after a relaxation, the largest force from `atoms.get_forces()` and the largest stress component from `atoms.get_stress()` (eV/Å³; use `general-property-units` to convert), taken from the atoms, not the filter;
- the numbers your acceptance criteria name, each with its unit.

## Judging and recording

These lines are evidence. Whether the run converged and the result holds is your decision as the chef. For each conclusion, write in the task's `decisions.md` the host and path of the log, the exact command you ran and the lines you relied on. Then recook with `mk attempt new --change ... --reason ...` if needed.

## Rules from experience

Each rule was learned from a finished task. The fields are explained in `docs/PLAYBOOK.md`.

### With a cell filter, set fmax to about a third of the atomic force limit

- **Applies when:** atoms and cell are relaxed together through `FrechetCellFilter` or `UnitCellFilter`, and the plan limits the atomic forces or the stress.
- **Do:** pass `fmax` of about 0.3 times the atomic force limit, and make the script accept a structure only on `atoms.get_forces()` and `atoms.get_stress()`, not on the optimizer's return value. Check that fmax divided by the volume per atom is below the stress limit.
- **Why:** the filter multiplies the atomic forces by the cell's deformation and divides the cell's term by the number of atoms (its default factor). So the optimizer can stop at fmax F while an atom still feels more than F, and it bounds the stress only to about F divided by the volume per atom.
- **Check:** the results give the largest atomic force and stress component of every structure, taken from the atoms, and each is within the plan's limits.
- **Evidence:** `tial-mace-screen` (ASE 3.30.0, MACE-MP-0b3 medium, 1013 Ti–Al cells, filter fmax 0.01 eV/Å). The optimizer reported convergence for all 75 structures that missed the plan's limits: 68 had atomic forces of 0.0100 to 0.0128 eV/Å against a limit of 0.01, and 7 had only a stress of 6.0e-4 to 6.2e-4 eV/Å³ against 6e-4. Continuing at fmax 0.003 brought all 75 within both limits in at most 28 steps, and moved the energies by under 0.05 meV/atom.
- **Origin:** owner's work

[ASE: Structure optimization](https://wiki.fysik.dtu.dk/ase/ase/optimize.html) · [Filters](https://wiki.fysik.dtu.dk/ase/ase/filters.html) · [Molecular dynamics](https://wiki.fysik.dtu.dk/ase/ase/md.html)
