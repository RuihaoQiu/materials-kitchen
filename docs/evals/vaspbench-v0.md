# VASPBench pilot on release v0

Date: 2026-12-09. Release: git tag `v0` (`5d8c363`). Benchmark: VASPBench from AutoDFT ([arXiv 2605.26179](https://arxiv.org/abs/2605.26179)), at commit `4c8e16f` of github.com/penghui-yang/AutoDFT. That repository has no licence, so the task texts and structures stay in ignored storage (`.kitchen/uploads/vaspbench/`, with checksums) and are not copied here.

This is a pilot of 6 of the 34 tasks. The builder picked one task of each common type. They were not drawn at random.

## Protocol

- **Inputs:** each task went to a dft-chef subagent with only `task.txt` and `structure.cif`, as in AutoDFT.
- **Held-out rule:** the chefs were not allowed to open the VASP wiki tutorial each task comes from, its example files, the AutoDFT code or the paper. Pages documenting individual INCAR tags were allowed.
- **Compute:** QiMing queue `v3-64`. The owner's allowance was at most 24 cores and 4 h per job, and 6 jobs and 10 core-hours per task. Chefs submitted without asking in chat.
- **Scoring:**
  - A task counts as solved when the chef recorded `passed` against acceptance criteria written before the run, and the head chef, checking against the outputs, agreed.
  - AutoDFT counts a task as solved when its workflow finishes with converged outputs. Ours is the stricter test.
- **Not independent:** the head chef that reviewed these tasks is the same session that builds MK.

## Results

| # | Task | Type | Verdict | Jobs | Core-h | Chef wall time | Chef cost (USD) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | Beta-tin_Si | full cell relaxation | solved | 3 | 4.80 | 37 min | 3.42 |
| 9 | CO | molecule relaxation | solved | 2 | 0.60 | 16 min | 2.32 |
| 17 | Fcc_Ni_DOS | spin-polarised DOS | solved | 3 | 0.15 | 14 min | 2.05 |
| 18 | Fcc_Si | E(V) and EOS fit | solved | 2 | 0.50 | 18 min | 2.43 |
| 22 | H2O_vibration | finite differences and DFPT | solved | 1 | 0.59 | 12 min | 1.92 |
| 27 | NiO_LSDA+U | DFT+U, antiferromagnetic | solved, with a caveat | 1 | 1.15 | 20 min | 2.26 |

**Score: 6 of 6 solved.**
- **Compute:** 12 jobs and 7.8 core-hours on CPU.
- **Chef cost:** about USD 14.4, or 2.4 per task.
- **Head chef:** about USD 3.3 more for handing out and reviewing the tasks.
- **Total:** about USD 18, or 3 per task.

**How cost was counted:**
- Opus 5.5 list prices, with cache writes at the 1-hour rate.
- Each chef read 2.9–6.5 M tokens from cache and wrote 0.03–0.05 M output tokens.
- Almost all of the cost is the context being re-read on each call. The number of calls (31–61 per task) drives it.

**NiO caveat:** the order asks for LSDA+U, but QiMing holds only PBE PAW potentials. The chef ran LDA exchange-correlation on PBE potentials. It disclosed this and added a consistent PBE+U cross-check, which gives the same physics (gap 3.4 against 3.5 eV, moment 1.73 against 1.79 µB). The absolute LSDA energy cannot be compared with references.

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

## Next

- Run the remaining 28 tasks on a release cut after PR #51 (`v1`), with the head chef in a fresh session.
- Compare that score and the cost per task with v0.
