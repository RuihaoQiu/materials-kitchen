# Ti–Al: an ML filter checked by DFT (2026-12-12)

A chain of two tasks: the ML chef screened Ti–Al structures with a universal machine-learning potential (`tial-mace-screen`), and the DFT chef checked the best of them with PBE (`tial-dft-confirm`). The head chef briefed both, passed on the owner's words, and reviewed both results. Task records are in the kitchen's ignored storage; this page keeps the numbers.

## Order and allowance

- **Order:** screen Ti–Al with a machine-learning potential, confirm the best candidates with DFT, and compare with experiment. The owner chose the system and approved MACE as the filter ("Yes, plan it").
- **Allowance** ("Yes, approve it"): queue `v3-64` only; at most 12 cores and 2 h per job; one job per chef at a time. ML chef: at most 4 jobs and 22 core-h. DFT chef: at most 5 jobs and 45 core-h, stopping to ask if the re-priced total passed 40.
- **Mid-way change:** "If this is just for demo, I think we wont need very strict rules." The DFT chef loosened its static limits from ±3 kB and 0.02 eV/Å to ±10 kB and 0.1 eV/Å, dropped one re-relaxation, and computed the three controls as single statics at their MACE geometry (upper bounds).

## ML screen (`tial-mace-screen`)

- **Model:** MACE-MP-0b3 medium, float64, checksum verified at every load.
- **Structures:** 987 ordered cells enumerated on fcc and hcp (up to 8 atoms) and bcc (up to 4), plus all 26 Materials Project (MP) Ti–Al and elemental structures. 1013 relaxations, all converged after one planned rerun of 75 marginal ones.
- **Selection rule, fixed before any DFT:** window W = max(50, 3 × RMS of MACE vs MP formation energies) = 50.8 meV/atom; the 12 lowest structures not in MP, at most two per composition; 3 controls about 100 meV/atom above the MACE hull.
- **Known phases, against MP:** RMS 16.9 meV/atom. MACE's lowest Ti phase is bcc (3.6 meV/atom below hcp), and it puts TiAl₃ L1₂ below D0₂₂.
- **Cost:** 4 jobs (pilot, screen, rerun, and later single points on the PBE geometries), 3.21 core-h.

## DFT check (`tial-dft-confirm`)

- **Settings:** VASP 6.3.0, PBE, PAW `Ti_pv` and `Al`, 520 eV, Methfessel–Paxton smearing 0.1 eV. Each structure: ISIF 3 relaxation at KSPACING 0.25 Å⁻¹, static at 0.15, ferromagnetic-start spin check for Ti-rich cells.
- **Convergence job:** at KSPACING 0.15 the compounds are within 0.4 meV/atom of the densest mesh, but fcc Al was still 3.4 meV/atom off. The Al reference was relaxed at 0.08 and computed at 0.04 (0.05 vs 0.04: 0.001 meV/atom). ENCUT 650 vs 520 and other smearing choices changed formation energies by under 1 meV/atom.
- **Cost:** 4 jobs, 36.30 core-h (4.66 convergence, 8.39 known phases, 18.30 and 4.95 candidates and controls).

## Results

**PBE hull:** ω-Ti (−5.8 meV/atom, below hcp), Ti₃Al D0₁₉ (−280.9), TiAl L1₀ (−406.3), TiAl₂ I4₁/amd (−431.8), TiAl₃ D0₂₂ (−397.6), Al. These are the four main low-temperature compounds of the experimental phase diagram. PBE putting ω-Ti below hcp Ti disagrees with experiment.

**Candidates:** none of the 12 is on the PBE hull.

| Candidate | Composition | MACE above its hull | PBE above the PBE hull |
| --- | --- | --- | --- |
| cand-01 | Ti₃Al | 0 | 118.1 |
| cand-02 | Ti₅Al₃ | 0 | 50.7 |
| cand-03 | TiAl | 0 | 63.8 |
| cand-04 | Ti₇Al | 0 | 84.6 |
| cand-05 | Ti₃Al₅ | 0 | 51.0 |
| cand-06 | TiAl₇ | 0 | 60.5 |
| cand-07 | Ti₃Al | 0.9 | 70.3 |
| cand-08 | Ti₅Al₃ | 1.8 | 144.4 |
| cand-09 | Ti₃Al₅ | 6.2 | 6.8 |
| cand-10 | TiAl | 7.4 | 236.4 (magnetic in PBE) |
| cand-11 | TiAl₂ | 7.7 | 123.6 |
| cand-12 | TiAl₅ | 7.7 | 66.9 |

The controls are 76.5, 116.9 and 124.7 meV/atom above the PBE hull (upper bounds).

**Direct tests of MACE against known ground states:**

| MACE predicted | MACE | PBE |
| --- | --- | --- |
| cand-01 (Ti₃Al, Cmmm) below Ti₃Al D0₁₉ | 12.2 meV/atom lower | 118.1 higher |
| cand-03 (TiAl, Fdd2) below TiAl L1₀ | 21.5 lower | 63.8 higher |
| TiAl₃ L1₂ below D0₂₂ | 31.6 lower | 28.6 higher |

**The filter, by the plan's checks:**

| Check | Result | Limit | Status |
| --- | --- | --- | --- |
| Recall | every PBE hull phase within 31.6 meV/atom of the MACE hull | inside W | met |
| Ranking | Spearman of hull distances 0.04 | ≥ 0.7 works, < 0.5 fails | failed |
| Accuracy | formation-energy MAE 89.9 meV/atom over 24 binaries, MACE more negative for every one (known phases 43.5, candidates 133.0) | ≤ 40 works, > 60 fails | failed |
| Controls | all above the PBE hull by more than 25 meV/atom | > 25 | met |
| Precision | 1 of 12 candidates within 50 meV/atom of the PBE hull | reported only | 8 % |

**Against experiment:**

| Phase | PBE formation energy (meV/atom) | Calorimetry (meV/atom) |
| --- | --- | --- |
| TiAl₃ D0₂₂ | −397.6 | −392 ± 24 |
| TiAl₂ I4₁/amd | −431.8 | −400 ± 27; −398 |
| TiAl L1₀ | −406.3 | −434 ± 32; −385 ± 10 |
| Ti₃Al D0₁₉ | −280.9 | −210 ± 20; −259 |

Calorimetry from the Rzyman, Moser and Gachon monograph, converted from kJ per mole of atoms. Lattice constants of Al, Ti, Ti₃Al, TiAl, TiAl₃ and TiAl₂ are within −0.9 to +0.6 % of experiment.

## Review

- The head chef rebuilt the PBE hull from the DFT chef's energies and got the same vertices and distances, and recomputed the error figures and the core-hours from the recorded job usage.
- **Finding:** the window was calibrated against MP's formation energies, which are 21–44 meV/atom more negative than this PBE for the same phases. The ML chef attributes this to MP's mixed GGA/GGA+U/r2SCAN scheme; that cause is not checked. MACE tracks MP more closely than PBE. Against PBE the known-phase RMS is 38.3 meV/atom and the rule gives W = 100. The ML chef redid the selection with W = 100: the same 12 candidates, and the same verdict.
- **Geometry vs energy:** MACE single points on the PBE-relaxed cells give almost the same error (candidates 130.5 meV/atom vs 133.0 at the MACE geometries). The failure is in MACE's energies for these orderings.
- **Not shown:** anything about other models, fine-tuned models or other alloy systems. About 750 unselected structures never saw DFT, so recall over the whole pool is not established.

## Still open

- A rule for the `mlip-choice` skill: calibrate an ML filter against the same DFT that will confirm it, not against MP's API formation energies.
