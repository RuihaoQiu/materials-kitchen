# VASPBench on release v0

Release: git tag `v0` (`5d8c363`). Benchmark: VASPBench from AutoDFT ([arXiv 2605.26179](https://arxiv.org/abs/2605.26179)), at commit `4c8e16f` of github.com/penghui-yang/AutoDFT. That repository has no licence, so the task texts and structures stay in ignored storage (`.kitchen/uploads/vaspbench/`, with checksums) and are not copied here.

The owner chose to run every task on v0, so that later releases have one baseline. So far 20 of the 34 tasks have been run, in two batches:
- **Batch 1, the pilot (6 tasks):** the builder picked one task of each common type; they were not drawn at random.
- **Batch 2 (14 tasks):** the owner picked half of the remaining 28 (#1–4, 6–8 and 10–16).

## Protocol

- **Inputs:** each task went to a dft-chef subagent with only `task.txt` and `structure.cif`, as in AutoDFT.
- **Held-out rule:** the chefs were not allowed to open the VASP wiki tutorial each task comes from, its example files, the AutoDFT code or the paper. Pages documenting individual INCAR tags were allowed.
- **Compute:** QiMing queue `v3-64`. The owner's allowance was at most 24 cores and 4 h per job, and 6 jobs and 10 core-hours per task. Chefs submitted without asking in chat.
- **Scoring:**
  - A task counts as solved when the chef recorded `passed` against acceptance criteria written before the run, and the head chef, checking against the outputs, agreed.
  - AutoDFT counts a task as solved when its workflow finishes with converged outputs. Ours is the stricter test.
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

## Results

Core-hours are used core-hours, from the collected LSF reports. Chef wall time is first to last message of the chef transcripts, summed over both chefs in batch 2. Cost is at Opus 5.5 list prices, with cache writes at the 1-hour rate.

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
| 22 | H2O_vibration | finite differences and DFPT | 1 | solved | 1 | 0.59 | 12 min | 1.92 |
| 27 | NiO_LSDA+U | DFT+U, antiferromagnetic | 1 | solved, with a caveat | 1 | 1.15 | 20 min | 2.26 |

**Score: 20 of 20 solved** (pilot 6 of 6, batch 2 14 of 14).

| | Batch 1 (6 tasks) | Batch 2 (14 tasks) |
| --- | --- | --- |
| Jobs | 12 | 24 |
| Core-hours used | 7.8 | 53.2 |
| Chef cost (USD) | 14.4 (2.4 per task) | 72.2 (5.2 per task) |
| Head chef cost (USD) | about 3.3 | not separated |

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
- **Small criteria missed, reported in the tasks' records:**
  - #2: F shielding moved 1.05 ppm with cutoff, against a 1 ppm limit.
  - #4: the HF gap moved 0.053 eV with k-points, against 0.03 eV.
  - #1: one forward slow-growth pull, so the barrier is an estimate.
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

## Next

- Run the last 14 tasks (#19–21, 23–26 and 28–34) on v0, with fewer chefs at once than batch 2's 14.
- Then cut `v1` and run all 34 on it, to compare the score and the cost per task.
