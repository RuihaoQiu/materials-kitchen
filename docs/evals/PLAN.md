# Evaluation plan

Agreed with the owner on 2026-12-11. It says what is measured when a release is compared with the one before it. Nothing here has been run yet except the v0 baseline on VASPBench.

## Two sets of tasks

| Set | Tasks | Seen by the builder? | What it shows |
| --- | --- | --- | --- |
| Regression | The 34 VASPBench tasks ([record](vaspbench-v0.md)) | Yes, every task and result | That a release did not get worse, and whether the DFT chef got more efficient |
| Hidden | Light tasks from MDGym and from CompMat-Bench | No | Whether a release is better at work the builder could not fit it to |

## Regression set: VASPBench

v0 solved 32 of 34, so the solved count has no room left. It stays as a floor: a later release must not solve fewer. Improvement is read from two measures the ledger already holds:

| Measure | Definition | v0 |
| --- | --- | --- |
| Finished in a single attempt | The task's ledger has exactly one attempt | 12 of 34 |
| Agent cost per task | The chef's cost at list prices, cache writes at the 1-hour rate | USD 3.8 mean, 2.9 median |

Limits of these two measures:
- **Attempts are not all rework.** A chef may plan several attempts, for example a convergence study. Until the ledger marks which attempts fix an earlier one, the count overstates the room to improve.
- **One attempt can hold many jobs,** so a chef could lower the count without working better. Read it together with jobs and core-hours.
- **Cost compares only like with like:** the same model, the same prices, and no interrupted run. Batch 2 of v0 was interrupted, which added about USD 12.
- **The builder has seen these tasks,** so both measures can be fitted. They show that known problems were fixed.

## Hidden set

| Chef | Source | Why |
| --- | --- | --- |
| MD chef | The LAMMPS problems of MDGym ([arXiv 2605.08941](https://arxiv.org/abs/2605.08941)) | The first test of this chef. The paper's best agent solved 21 % of the easy problems, so there is room |
| DFT chef | The VASP tasks of CompMat-Bench ([arXiv 2610.00636](https://arxiv.org/abs/2610.00636), [repository](https://github.com/cz2014/CompMat-Bench), CC-BY-4.0) | Steps of published studies, graded by fixed rules without rerunning expensive calculations |

The ML chef has no benchmark in this plan, and neither do chains across stations.

**Keeping it hidden.** The builder is the session that writes fixes. It must never read the hidden tasks, their per-task results or the chefs' transcripts.
- A separate session downloads the benchmarks, chooses the tasks, starts the chefs and grades the results.
- It reports to the builder only totals: tasks solved, core-hours and agent cost, per chef.
- Grading uses each benchmark's own reference values and graders, not a review by the builder.

**Keeping it light.**
- Tasks are chosen from the benchmark's own labels (difficulty, reference run time, task type), not by reading and judging them. The aim is about 1 core-hour or less per task.
- Each task runs once per release. A task is repeated only when its verdict differs from the previous release.

**Isolation,** from what batch 3 of VASPBench showed:
- one fresh chef per task, with its own folder for saved output;
- a cluster note without settings from earlier tasks;
- no access to the benchmarks' papers or repositories during a run.

## Before the first hidden run

- **Version stamp:** each task records the MK commit and the skills it ran with, so a result is tied to a release.
- **MDGym's files:** where they are and under what licence. The paper says they are released; this was not checked.
- **A way to start the separate session.** The command-line login has not worked for the owner, so this may be a second desktop session.

## The owner's open decisions

- How many hidden tasks per chef, and the compute and agent budget for one release test.
- Which release is the baseline for the hidden set.
- Whether Quantum ESPRESSO is installed, which three other benchmarks need (DFT-Agent Bench, DFTBench, part of AutoMat).
