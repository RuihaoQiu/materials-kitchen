---
name: vasp-outcar
description: Search a VASP OUTCAR with grep, tail and awk to find whether the run finished, how its electronic and ionic loops ended, and its last energies, forces, stress and magnetization. Use when tasting a VASP run, on the remote server or on a collected copy.
---

# Reading a VASP OUTCAR

An OUTCAR can be hundreds of MB. Search it where it lives, normally in the attempt's run folder on the cluster, and bring back only the lines you need. Never `cat` the whole file or copy it back just to read it. Start with `tail -n 40 OUTCAR` to see where the run stopped.

These commands are for a Linux shell, as on the cluster. Run the `grep`, `tail`, `head` and `wc` ones through `mk remote-read TASK -- grep -c "General timing" vasp/OUTCAR` (paths from the run folder), which records each read in the ledger. It runs one command with no pipes, so the `awk` ones need a collected copy or a shell on the cluster; say which in `decisions.md`. For a compressed file use `zgrep`. Each one reads the file once, line by line, so file size is not a problem.

## What to search for

**Did the run reach its end?** `1` means VASP reached its final timing report. A finished run is not a converged one.

```sh
grep -c "General timing and accounting" OUTCAR
```

**Which settings did VASP use?** These are the values it actually ran with. Compare them with the attempt's INCAR.

```sh
grep -E "^ +(NELM|EDIFF|EDIFFG|NSW|IBRION|ISIF|ISPIN|ENCUT) += " OUTCAR
```

**How many electronic steps did each ionic step take?** A count equal to NELM means that step used every allowed electronic step.

```sh
grep -oE "Iteration +[0-9]+\( *[0-9]+\)" OUTCAR | tr '()' '  ' \
  | awk '{last[$2]=$3} END {for (i in last) print "ionic", i, "electronic", last[i]}' | sort -k2n | tail
```

**How did each electronic loop end?** VASP 6 says so itself:
- `because EDIFF is reached` means the loop met EDIFF.
- `EDIFF was not reached (unconverged)` and `because hard stop was set` mean it did not.

```sh
grep -n "aborting loop" OUTCAR
```

VASP 5 prints no exit message. Instead, compare both numbers on a step's last `total energy-change` line with EDIFF. The second number is sometimes printed without its `E`, for example `0.27-111`.

```sh
grep "total energy-change" OUTCAR | tail -3
```

**Last energies (eV).** These are `free energy TOTEN` and `energy(sigma->0)` of the last finished ionic step. Lines inside the electronic loop also mention `TOTEN`, so search after this header. The second line also holds `energy  without entropy`; the `vasp-static` skill says when to report that one instead.

```sh
grep -A4 "FREE ENERGIE OF THE ION-ELECTRON SYSTEM" OUTCAR | grep -E "TOTEN|sigma->0" | tail -2
```

**Largest force in the last ionic step (eV/Å),** counting only what is free to move. Compare it with |EDIFFG| when EDIFFG is negative. Give it the run's POSCAR too: a direction that selective dynamics holds (`F`) is left out, as VASP leaves it out of EDIFFG. A held atom still feels a force, often a large one, so the largest force over all atoms says nothing about convergence. Without `Selective dynamics` every atom counts.

```sh
awk 'FNR == NR {
    if (FNR == 6) counts = ($1 ~ /^[0-9]+$/) ? 6 : 7
    if (FNR == counts) {for (i = 1; i <= NF; i++) atoms += $i; first = FNR + 2}
    if (counts && FNR == counts + 1 && /^[Ss]/) {selective = 1; first = FNR + 2}
    if (counts && FNR >= first && FNR < first + atoms)
      for (c = 1; c <= 3; c++) free[FNR - first + 1, c] = (!selective || $(c + 3) ~ /^[Tt]/)
    next}
  /TOTAL-FORCE/ {inblock = 1; rules = 0; max = 0; atom = 0; next}
  inblock && /^ -+$/ {if (rules++) {inblock = 0; last = max}; next}
  inblock {atom++; f = 0; for (c = 1; c <= 3; c++) if (free[atom, c]) f += $(c + 3)^2
    if (sqrt(f) > max) max = sqrt(f)}
  END {print last}' POSCAR OUTCAR
```

**Did the relaxation stop because it met EDIFFG?** `1` means VASP stopped the ionic loop on its criterion. `0` in a relaxation means it stopped for another reason, such as reaching NSW or running out of wall time.

```sh
grep -c "reached required accuracy" OUTCAR
```

**Stress and pressure (kB).** Columns are XX YY ZZ XY YZ ZX, and positive is compressive. Use the `general-property-units` skill before comparing with ASE or ML stresses.

```sh
grep -E "in kB|external pressure" OUTCAR | tail -2
```

**Cell volume (Å³).** `volume of cell` is printed with only two decimals, too coarse for an E(V) fit or a small volume change. Take the volume from the last `direct lattice vectors` block (its first three columns) instead:

```sh
grep -A3 "direct lattice vectors" OUTCAR | tail -n 3 | awk '{a[NR]=$1; b[NR]=$2; c[NR]=$3}
  END {printf "%.6f\n", a[1]*(b[2]*c[3]-c[2]*b[3]) - b[1]*(a[2]*c[3]-c[2]*a[3]) + c[1]*(a[2]*b[3]-b[2]*a[3])}'
```

**Fermi energy (eV)** for the last electronic step, and **total magnetization** (spin-polarized runs, `ISPIN = 2`, only):

```sh
grep "E-fermi" OUTCAR | tail -1
grep "number of electron" OUTCAR | tail -1
```

**Warnings.** VASP 6 draws a boxed banner; VASP 5 writes `WARNING`. Read each one with `grep -n -A10` on its line.

```sh
grep -nE "W +W +AA +RRRRR|WARNING" OUTCAR
```

**Time used**, in seconds. Missing if the run did not finish.

```sh
grep -E "Elapsed time|Total CPU time" OUTCAR
```

## Judging and recording

These lines are evidence. Whether the run is converged, and what to change next, is your decision as the chef. For each conclusion, write in the task's `decisions.md`:

- the host and path of the OUTCAR
- the exact command you ran (with `mk remote-read`, the ledger holds it and a checksum of its output)
- the lines you relied on

For example: "Ionic step 12 used all 60 electronic steps and VASP printed `EDIFF was not reached`, so attempt 3 raises NELM and changes ALGO." Then recook with `mk attempt new --change ... --reason ...`.

A read outside `mk remote-read` (an `awk` over SSH) leaves no record but `decisions.md`.

[VASP wiki: OUTCAR](https://www.vasp.at/wiki/index.php/OUTCAR) · [EDIFF](https://www.vasp.at/wiki/index.php/EDIFF) · [EDIFFG](https://www.vasp.at/wiki/index.php/EDIFFG)
