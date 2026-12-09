---
name: lammps-log
description: Search a LAMMPS log.lammps with grep, tail and awk to find whether the run finished, how each minimize and run ended, the last thermo line of each run, averages and drift of any thermo column, neighbor-list and lost-atom problems, and speed. Use when tasting a LAMMPS run, on the remote server or on a collected copy.
---

# Reading a LAMMPS log

`log.lammps` (or the file given with `-log`) holds the echoed input, a thermo block for each `minimize` and `run`, and a summary after each. The same text usually goes to the job's standard output too. Search it where it lives and bring back only the lines you need; for a long run, start with `tail -n 40 log.lammps`.

These commands are for a Linux shell, as on the cluster. Run the `grep`, `tail`, `head` and `wc` ones through `mk remote-read TASK -- tail -n 40 lammps/log.lammps` (paths from the run folder), which records each read in the ledger; the `awk` ones need a collected copy or a shell on the cluster. They assume the default one-line thermo output, not `thermo_style multi` or `yaml`.

## What to search for

**Did the input reach its end?** `1` means LAMMPS reached its last line. A finished run is not an equilibrated one.

```sh
grep -c "Total wall time" log.lammps
```

**Which LAMMPS, and which units?** The units set what every number means: with `metal`, energies are eV, pressures bar and time ps. Use the `general-property-units` skill before comparing with other codes.

```sh
head -n 1 log.lammps
grep -E "^units " log.lammps
```

**Errors and warnings.** Nothing printed is good news. `Lost atoms` means atoms left the box, usually because the structure blew up (a too-long timestep, overlapping atoms, or a potential used outside its range).

```sh
grep -nE "ERROR|WARNING|Lost atoms" log.lammps
```

**Each minimize and run, and how long it took.** Every `minimize` or `run` command is followed by a `Loop time` line once it ends.

```sh
grep -nE "^(minimize|run) |^Loop time" log.lammps
```

**How did each minimization stop?** `energy tolerance` and `force tolerance` mean it met the criterion you set. `max iterations` and `max force evaluations` mean it ran out of steps. `linesearch alpha is zero` means it could not make progress: check the final forces and pressure before trusting the structure.

```sh
grep -A6 "Minimization stats" log.lammps
```

With `fix box/relax`, the box is relaxed relative to the cell at the start of each `minimize`, so the LAMMPS manual advises repeating the minimization until the box stops changing.

**Last thermo line of each run.** Compare the header to know which column is which.

```sh
awk '/^ *Step /{inblock=1; header=$0; next}
  /^Loop time/{inblock=0; n++; print "run " n " header:" header; print "run " n " last:  " last; next}
  inblock && $1 ~ /^[0-9]+$/ {last=$0}' log.lammps
```

**Mean, spread and drift of one thermo column in the last run.** Set `col` to a name from the header (`Temp`, `Press`, `PotEng`, `Econserve`, `Volume` and so on) and `from` to the first step to include, so the window skips equilibration. The first row of a run repeats the last row of the run before.

```sh
awk -v col=Temp -v from=0 '/^ *Step /{c=0; for (i=1;i<=NF;i++) if ($i==col) c=i; inblock=1; n=0; s=0; ss=0; next}
  /^Loop time/{inblock=0; next}
  inblock && c && $1 ~ /^[0-9]+$/ && $1 >= from {n++; s+=$c; ss+=$c*$c; if (n==1) first=$c; last=$c}
  END {m=s/n; print col, "mean", m, "std", sqrt(ss/n-m*m), "first", first, "last", last, "n", n}' log.lammps
```

For energy conservation, read `Econserve` (thermostatted runs; it includes the thermostat's energy) or `TotEng` (NVE) and compare its first and last values with the size of the fluctuations. These columns exist only if the input's `thermo_style` asked for them.

**Neighbor lists.** A non-zero `Dangerous builds` count means atoms may have moved more than half the skin distance between list builds, so some interactions could have been missed. The usual fix is `neigh_modify every 1 delay 0 check yes` or a larger skin.

```sh
grep -E "Neighbor list builds|Dangerous builds" log.lammps
```

**Speed**, for estimating the wall time of a longer run:

```sh
grep -E "^Performance|Total wall time" log.lammps
```

## Judging and recording

These lines are evidence. Whether the system is equilibrated and the sampling long enough is your decision as the chef. For each conclusion, write in the task's `decisions.md`:

- the host and path of the log
- the exact command you ran (with `mk remote-read`, the ledger holds it and a checksum of its output)
- the lines you relied on

Choose the equilibration window from the output, not in advance. Have the input write thermo lines (and any `fix ave/time` file) from the first step of the run, then set `from` where the column you average (`Volume`, `Lx`, `PotEng`) stops drifting, and say in `decisions.md` which lines showed it.

For example: "Temp over steps 10000–20000 averages 298.8 K with a spread of 7.5 K and no trend, so the sampling window is accepted." Then recook with `mk attempt new --change ... --reason ...` if it is not.

The scheduler's own report (for LSF, `Successfully completed` in the job's `.out`) only says the process exited normally. Read the job's `.err` file too: MPI and module problems appear there, not in the log.

[LAMMPS manual: Output from LAMMPS](https://docs.lammps.org/Run_output.html) · [minimize](https://docs.lammps.org/minimize.html) · [fix box/relax](https://docs.lammps.org/fix_box_relax.html) · [neigh_modify](https://docs.lammps.org/neigh_modify.html) · [thermo_style](https://docs.lammps.org/thermo_style.html)
