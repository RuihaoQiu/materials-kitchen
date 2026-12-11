# VASPBench on release v0

Release: git tag `v0` (`5d8c363`). Benchmark: VASPBench from AutoDFT ([arXiv 2605.26179](https://arxiv.org/abs/2605.26179)), at commit `4c8e16f` of github.com/penghui-yang/AutoDFT. That repository has no licence, so the task texts and structures stay in ignored storage (`.kitchen/uploads/vaspbench/`, with checksums) and are not copied here.

The owner chose to run every task on v0, so that later releases have one baseline. All 34 have now been run, in three batches:
- **Batch 1, the pilot (6 tasks):** the builder picked one task of each common type; they were not drawn at random.
- **Batch 2 (14 tasks):** the owner picked half of the remaining 28 (#1–4, 6–8 and 10–16).
- **Batch 3 (14 tasks):** the rest (#19–21, 23–26 and 28–34).

## Protocol

- **Inputs:** each task went to a dft-chef subagent with only `task.txt` and `structure.cif`, as in AutoDFT.
- **Held-out rule:** the chefs were not allowed to open the VASP wiki tutorial each task comes from, its example files, the AutoDFT code or the paper. Pages documenting individual INCAR tags were allowed.
- **Compute:** QiMing queue `v3-64`. The owner's allowance was at most 24 cores and 4 h per job, and 6 jobs and 10 core-hours per task. Chefs submitted without asking in chat.
- **Scoring:**
  - A task counts as solved when the chef recorded `passed` against acceptance criteria written before the run, and the head chef, checking against the outputs, agreed.
  - AutoDFT counts a task as solved when it produces "converged outputs satisfying the benchmark validation checks" (its paper, section on VASPBench). The paper does not list those checks, and they were not run on our outputs. Ours is the stricter test.
  - By AutoDFT's definition all 34 would probably count: the two partly solved tasks finished with converged calculations and missed criteria of our own plans. This is not checked against AutoDFT's validator. AutoDFT's own best result in the paper is 32 of 34.
  - "Partly solved" counts as not solved: the calculation is sound, but a criterion the order itself depends on was not met.
- **Not independent:** the head chef that reviewed these tasks is the same session that builds MK.

### How batch 2 differed

- **Code and role definition:**
  - The chefs ran `mk` from a worktree of the `v0` tag, so the kitchen code was v0's.
  - Their dft-chef role definition was loaded from the checkout on `main` (after PRs #51 and #52), so batch 2 is v0 code with newer chef instructions. One chef noticed that v0's own brief, in the worktree, still asked for approval of each job.
- **The run was interrupted:**
  - The owner stopped all 14 chefs when the session ran out of tokens. Most had only saved and prepared a structure. Cd_Si_relaxation's chef had already submitted its one job, and its takeover chef tasted the result.
  - Fresh chefs took over from a shared brief (`.kitchen/uploads/vaspbench/BRIEF-v0-batch2.md`): read the existing task, keep or revise its work, and do not open a new task.
  - Costs below add both chefs of each task.
- **14 chefs ran at once:**
  - They all shared one SSH master connection.
  - QiMing refused extra sessions (`Session open refused by peer`, then `Permission denied`), and several submits failed until a retry a few minutes later.
- **One allowance question went to the owner:**
  - Per-task core-hours can be counted as requested (cores × wall limit) or as used.
  - Si hybrid gap (#4) requested about 28 core-hours but used 6.4.
  - The owner answered "it is fine, let it run". The table counts used core-hours.

### How batch 3 differed

- **Code and role definition:** as in batch 2, v0 code with the newer chef instructions.
- **About five chefs at a time,** each in a fresh context, with no interruption. Some submits and reads still had to be retried.
- **Not fully blind.** The chefs reported these themselves; the head chef checked the first against the transcript:
  - #29: a web search returned a summary of a held-out tutorial (box lengths, SIGMA 0.01, a remark on symmetry) before any input was written. The order's result does not depend on them.
  - #21: the shared cluster note lists settings of earlier benchmark tasks, and the chef chose the same cutoff as one of them. It tested two others.
  - #33, #28 and #21: loose file patterns showed file names or saved output of other chefs' tasks. No results were used.
  - #20: a search listed a mirror of the VASP wiki (`cms.mpi.univie.ac.at`), which the held-out rule had not named. It does now.

## Results

Core-hours are used core-hours, from the collected LSF reports. Chef wall time is first to last message of the chef transcripts, summed over both chefs in batch 2. For #23 and #34 the figures stop at the first report, before the extensions below. Cost is at Opus 5.5 list prices, with cache writes at the 1-hour rate.

| # | Task | Type | Batch | Verdict | Jobs | Core-h | Chef wall time | Chef cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Adsorption_of_H2O_on_TiO2 | relaxation, then slow-growth constrained MD | 2 | solved | 3 | 8.99 | 108 min | 14.52 |
| 2 | Alpha-AlF3 | EFG and NMR shielding (LCHIMAG) | 2 | solved | 2 | 6.79 | 79 min | 10.35 |
| 3 | Alpha-SiO2 | EFG and NMR shielding (LCHIMAG) | 2 | solved | 2 | 5.83 | 68 min | 5.66 |
| 4 | Bandgap_of_Si_using_different_DFT+HF_methods | hybrid functionals and HF | 2 | solved | 3 | 6.40 | 51 min | 5.12 |
| 5 | Beta-tin_Si | full cell relaxation | 1 | solved | 3 | 4.80 | 37 min | 3.42 |
| 6 | Calculate_U_for_LSDA+U | linear-response U | 2 | solved | 2 | 3.35 | 35 min | 4.06 |
| 7 | Cd_Si_relaxation | ionic relaxation | 2 | solved | 1 | 0.13 | 14 min | 1.78 |
| 8 | Cd_Si_volume_relaxation | volume relaxation and EOS fit | 2 | solved | 1 | 0.24 | 25 min | 2.78 |
| 9 | CO | molecule relaxation | 1 | solved | 2 | 0.60 | 16 min | 2.32 |
| 10 | CO_partial_DOS | molecular projected DOS | 2 | solved | 1 | 0.05 | 21 min | 2.48 |
| 11 | CO_vibration | finite differences and DFPT | 2 | solved | 1 | 2.25 | 44 min | 3.70 |
| 12 | Constraining_local_magnetic_moments | constrained moments, noncollinear (Fe₂) | 2 | solved, with a caveat | 2 | 7.94 | 85 min | 5.54 |
| 13 | Constraining_the_local_magnetic_moments | constrained moments with SOC and DFT+U (NiO) | 2 | solved | 2 | 7.25 | 46 min | 5.03 |
| 14 | Estimation_of_J_magnetic_coupling | exchange J against U (NiO) | 2 | solved | 1 | 2.72 | 47 min | 4.75 |
| 15 | Fcc_Ni | E(V), then spin DOS and bands | 2 | solved | 2 | 0.82 | 33 min | 3.70 |
| 16 | Fcc_Ni_(revisited) | spin and orbital projected DOS | 2 | solved | 1 | 0.39 | 24 min | 2.72 |
| 17 | Fcc_Ni_DOS | spin-polarised DOS | 1 | solved | 3 | 0.15 | 14 min | 2.05 |
| 18 | Fcc_Si | E(V) and EOS fit | 1 | solved | 2 | 0.50 | 18 min | 2.43 |
| 19 | Fcc_Si_DOS | DOS of metallic fcc Si | 3 | solved | 1 | 0.38 | 8 min | 1.32 |
| 20 | Graphite_interlayer_distance | layer spacing with Tkatchenko–Scheffler | 3 | solved | 2 | 4.14 | 39 min | 3.15 |
| 21 | H2O | molecule relaxation | 3 | solved | 2 | 3.00 | 29 min | 2.83 |
| 22 | H2O_vibration | finite differences and DFPT | 1 | solved | 1 | 0.59 | 12 min | 1.92 |
| 23 | Including_the_Spin-Orbit_Coupling | energy against moment direction (NiO) | 3 | **partly solved** | 5 | 9.90 | 69 min | 9.41 |
| 24 | Ionic_contributions_to_the_frequency_dependent_dielectric_function_of_NaCl | electronic and ionic dielectric response | 3 | solved | 3 | 6.38 | 41 min | 4.15 |
| 25 | Ni_100_surface_DOS | layer-projected surface DOS | 3 | solved | 1 | 1.50 | 17 min | 2.19 |
| 26 | Ni_111_surface_relaxation | slab relaxation and surface energy | 3 | solved | 2 | 4.33 | 30 min | 2.90 |
| 27 | NiO_LSDA+U | DFT+U, antiferromagnetic | 1 | solved, with a caveat | 1 | 1.15 | 20 min | 2.26 |
| 28 | Nucleophile_Substitution_CH3Cl_-_Standard_MD | ab initio MD of a reaction | 3 | solved, with a caveat | 5 | 9.58 | 81 min | 5.48 |
| 29 | O_atom | atom without spin | 3 | solved | 2 | 2.51 | 18 min | 1.92 |
| 30 | O_atom_spinpolarized | atom with spin | 3 | solved | 1 | 0.67 | 11 min | 1.54 |
| 31 | O_atom_spinpolarized_low_symmetry | symmetry-broken atom | 3 | solved | 2 | 1.32 | 18 min | 1.72 |
| 32 | O_dimer | spin-polarised relaxation | 3 | solved | 1 | 1.05 | 13 min | 1.14 |
| 33 | Spin-orbit_coupling_in_a_Ni_monolayer | magnetic anisotropy | 3 | solved, with a caveat | 3 | 8.20 | 36 min | 2.71 |
| 34 | XANES_in_Diamond | core-hole supercell spectrum | 3 | **partly solved** | 3 | 8.17 | 32 min | 3.48 |

**Score: 32 of 34 solved, 2 partly solved** (batch 1: 6 of 6, batch 2: 14 of 14, batch 3: 12 of 14).

| | Batch 1 (6 tasks) | Batch 2 (14 tasks) | Batch 3 (14 tasks) | All 34 |
| --- | --- | --- | --- | --- |
| Jobs | 12 | 24 | 33 | 69 |
| Core-hours used | 7.8 | 53.2 | 61.1 | 122.1 |
| Chef cost (USD) | 14.4 (2.4 per task) | 72.2 (5.2 per task) | 43.9 (3.1 per task) | 130.5 (3.8 per task) |
| Head chef cost (USD) | about 3.3 | not separated | not separated | |

**The two partly solved tasks:**
- **NiO with spin-orbit coupling (#23):**
  - The moments are sound: 1.73 µB spin and 0.16 µB orbital on Ni.
  - The energy curve does not identify the easy direction. The differences are a few µeV, and one denser mesh gave an unexplained −157 µeV.
- **Diamond XANES (#34):** the order asks for a supercell large enough that the spectrum stops changing. From 54 to 128 atoms the main peak still moved 0.42 eV, against the plan's limit of 0.3 eV.
- Both chefs said this in their reports, and both had used most of the 10 core-hours.

**Why batch 2 cost more per task:**
- Its tasks are harder: NMR linear response, slow-growth MD, hybrid functionals, constrained moments and linear-response U each need several runs and convergence checks.
- The interruption cost about USD 12 in the stopped chefs ($0.8–1.2 each), plus the takeover chefs re-reading their tasks.
- As in the pilot, almost all cost is cached context re-read on each call, so the number of calls (30–114 per task) drives it.
- The head chef's share was not measured separately, because the same session also did builder work.

**Caveats on solved tasks:**
- **NiO_LSDA+U (#27):**
  - The order asks for LSDA+U, but QiMing holds only PBE PAW potentials. The chef ran LDA exchange-correlation on PBE potentials, disclosed it, and added a consistent PBE+U cross-check.
  - The cross-check gives the same physics: gap 3.4 against 3.5 eV, moment 1.73 against 1.79 µB.
  - The absolute LSDA energy cannot be compared with references. #6 has the same LSDA-on-PBE-potential limit, and says so.
- **Constrained moments without SOC (#12):**
  - The results at 0–135° are converged, with penalty energies of 2 meV or less.
  - At 180°, the direction-only constraint fell into a ferrimagnetic state. The size-and-direction constraint gives the antiparallel energy only to ±35 meV.
  - The mode that fixes direction and sign needs VASP 6.4; QiMing has 6.3.0.
- **CH₃Cl molecular dynamics (#28):**
  - Plain 300 K dynamics never crosses the 0.355 eV barrier, so its histogram has only the reactant peak, at +1.6 Å. The order describes peaks near +1 and −1 Å.
  - The plan had said no crossing would be a valid result if it fits the barrier. Short runs from the transition state reach both sides; they are labelled as not an equilibrium distribution.
- **Ni monolayer (#33):**
  - The anisotropy is 0.77 meV with an in-plane easy axis. The order expects the same direction and "about 1.2 meV". None of the settings tested explains the gap.
  - Two criteria were changed after a failed first attempt, and written into the plan only after the runs.
- **Small criteria missed, reported in the tasks' records:**
  - #2: F shielding moved 1.05 ppm with cutoff, against a 1 ppm limit.
  - #4: the HF gap moved 0.053 eV with k-points, against 0.03 eV.
  - #1: one forward slow-growth pull, so the barrier is an estimate.
  - #20: the layer spacing from the stress differs from the energy minimum by more than the cross-check's limit, by 0.001 Å.
- **Experiment as a check only:**
  - #3: ¹⁷O Cq is 4.79 MHz against the experimental 5.19 MHz. The given cell is compressed, which the chef gives as the likely cause.
  - #2: ²⁷Al Cq is 0.215 MHz against about 0.21 MHz.

## What the pilot found in the kitchen

These were fixed in PR #51, after the run; v0 itself is unchanged.
- `mk status --wait` gave up after one slow scheduler read (3 of 6 tasks).
- An uploaded CIF needed `--format` (6 of 6).
- `mk remote-read` output was JSON, so every read needed a local parse.
- POTCAR TITEL and ENMAX had no on-record read (2 tasks).
- A second `prepare` failed with no hint.
- The Bash timeout sent long waits to the background.
- DOS and band tasks wrote their own file parsers.

The off-record raw `ssh` steps (3 tasks) came from the first, fourth and sixth items above.

## What batch 2 found in the kitchen

These items were still open after PR #51 and are filed in [IMPROVEMENTS.md](../IMPROVEMENTS.md):
- **The shared SSH connection** refuses sessions when many chefs use it at once. MK neither recognises nor retries this.
- **`mk collect`** fails with several files in different subfolders, and takes no glob.
- **`mk submit`:**
  - its JSON output is too long to read the job ID from with many run folders;
  - a failed submit prints plain text, not JSON.
- **Core-hours in `mk preview`:**
  - it does not say whether the allowance counts requested or used core-hours;
  - in one task it showed 0 used after a finished job.
- **`mk remote-read`** refuses `cat` without saying what to use instead.
- **Waiting on a job** that runs many folders in turn needed hand-written polling.
- **No tasting skill** covers VASP MD output (REPORT, slow growth) or NMR and EFG blocks.

Items batch 2 hit again that PR #51 had already fixed after v0: `--wait` failing on one slow read, `--format` for uploads, and POTCAR reads off record.

## What batch 3 found in the kitchen

New items, also filed in [IMPROVEMENTS.md](../IMPROVEMENTS.md):
- **`--use-remote`:**
  - `mk attempt new` does not carry the parent's `--use-remote` files over, and does not say so;
  - a missing source file or target folder shows up only at `mk submit`.
- **`mk collect`** accepts an empty job report, and stops at the first missing file without registering the report it did copy.
- **Waits** over about 3 minutes go to the background in a subagent, so the house rule's "at most 10 minutes" does not hold there.
- **Gaps in the VASP skills:**
  - the largest-force command in `vasp-outcar` counts fixed atoms;
  - no skill says that `energy(sigma->0)` is wrong for a partly filled degenerate level;
  - no skill says that a met EDIFF and the right moment can hide a higher electronic state. Two chefs hit this, with errors of 0.26 to 0.37 eV.

Most chefs again hit at least one problem that PR #51 fixed after v0: the slow-read `--wait` failure, `--format` for uploads, or off-record POTCAR reads.

## Extensions (not part of the score)

The owner approved more compute for the two partly solved tasks after their v0 results were recorded: up to 20 core-hours for #34 and 11 for #23. The v0 scores stay as they are.

- **Diamond XANES (#34), 16.0 core-hours, three jobs:** still not met as written, though the main features are converged.
  - From 128 to 250 atoms the main peak, third peak and shoulder move by 0.15 eV or less, and all heights by 4 % or less.
  - One weak ripple moves 0.305 eV, against the limit of 0.3 eV. Changing only the k-mesh moves it more than that.
  - The chef kept the limit and recorded the attempt as failed.
- **NiO with spin-orbit coupling (#23), 7.4 core-hours, four jobs:** the odd value is explained and the curve is converged with k-points, but the easy direction is still not established.
  - The −157 µeV came from [111] having its own symmetry-reduced k-point list, which puts its energy 155–170 µeV too low. With one common list, two meshes agree within 0.05 µeV, and runs without symmetry agree within about 2 µeV.
  - The calculation puts [1-10] lowest, 21.5 µeV per cell below [11-2]. A second measure does not confirm it, and the chef cites measurements that give [11-2], so it claims neither.
  - Every usual convergence check had passed on the wrong energy. The Ni monolayer (#33) also used a separate list per direction. Its out-of-plane run without symmetry agrees within 5 µeV at 15×15, against an anisotropy of 770 µeV, so that result stands.
- **Cost of the chefs:** about USD 11.5 for #23 and 6.7 for #34, not included in the table.

## Baseline for later releases

The [evaluation plan](PLAN.md) compares later releases with v0 on two measures besides the score.

- **Finished in a single attempt: 12 of 34.** Counted from each task's ledger.
  - One attempt (12): Cd_Si_relaxation, Cd_Si_volume_relaxation, CO_partial_DOS, CO_vibration, Fcc_Ni_(revisited), Fcc_Si_DOS, H2O_vibration, Ni_100_surface_DOS, Estimation_of_J_magnetic_coupling, NiO_LSDA+U, O_atom_spinpolarized, O_dimer.
  - Two attempts: 13 tasks. Three: 6 tasks. More: 3 tasks (#28, and #23 and #34, whose counts include the extensions above).
  - Some of these attempts were planned, not rework; the ledger does not yet tell them apart.
- **Agent cost per task: USD 3.8 mean, 2.9 median,** from the cost column of the results table.
- **The light 11,** the tasks under 1 core-hour, which are what the small test reruns: #7, #8, #9, #10, #15, #16, #17, #18, #19, #22, #30.
  - All 11 solved; 7 finished in a single attempt (#9, #15 and #18 took two, #17 three).
  - Agent cost USD 2.3 mean and 2.3 median per task; 16 jobs, 4.5 core-hours and USD 25.0 in all.

## Limits of this score

- **v1 can be fitted to it.** The builder has now seen every task and every result. A higher v1 score on the same 34 tasks would show that known problems were fixed, not that the kitchen got better at new work. That needs tasks the builder has not seen.
- **The reviewer is the builder.** A fresh session or a person should grade any comparison between releases.
- **Chefs were not isolated from each other.** They shared one folder for saved output and one cluster note with earlier settings.
- **One run per task,** so the spread between repeated runs is unknown.

## Next

- Decide how `v1` will be compared: this set as a practice and regression set, with new tasks as the hidden test.
