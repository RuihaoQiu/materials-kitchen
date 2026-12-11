# Evaluation plan

Agreed with the owner on 2026-12-11. It says what is measured when a release is compared with the one before it, and against what baselines. Nothing here has been run yet except the v0 baseline on VASPBench.

## Two sets of tasks

| Set | Tasks | Seen by the builder? | What it shows |
| --- | --- | --- | --- |
| Regression | The 34 VASPBench tasks ([record](vaspbench-v0.md)) | Yes, every task and result | That a release did not get worse, and whether the DFT chef got more efficient |
| Hidden | The VASP and LAMMPS tasks of CompMat-Bench | No | Whether a release is better at work the builder could not fit it to |

## Two tests

The owner's decision, 2026-12-11: the small run is a test of whether a change improved anything, not the test of a release. That a release runs the full sets is this plan's assumption.

| Test | When | Tasks | Estimated cost |
| --- | --- | --- | --- |
| Small test | After a change or a group of changes, to check whether it improved | The 11 lightest VASPBench tasks, and the first 10 VASP and first 5 LAMMPS hidden tasks | Up to about 20 core-h, USD 60 |
| Release test | When the owner calls a release | All 34 VASPBench tasks, and all 28 VASP and 10 LAMMPS hidden tasks | About 150 core-h, USD 220 |

- **Basis of the estimates.** Small test: 4.5 core-h and USD 25 for the light 11 (v0's actual use), plus up to 15 core-h and USD 35 for 15 hidden tasks. Release test: 122.1 core-h and USD 130.5 for all 34 (v0's actual use), plus about 30 core-h and USD 87 for 38 hidden tasks. The hidden figures are estimates: USD 2.3 per task is v0's average for light tasks, and the core-hours follow the CompMat-Bench paper's 75 core-hours for its 94 single tasks.
- **The small test wears out.** Each time its hidden totals decide whether a change is kept, its 15 tasks become a little less hidden. The other 18 VASP and 5 LAMMPS tasks are used only in a release test, so that result stays cleaner.
- **The baseline arm** (the plain agent) and the noise check run once, not for each test.

## Regression set: VASPBench

v0 solved 32 of 34, so the solved count has no room left. It stays as a floor: a later release must not solve fewer. Improvement is read from two measures the ledger already holds.

**The small test runs only the light tasks:** the 11 that used under 1 core-hour in v0. The release test runs all 34.

| Measure | Definition | v0, light 11 | v0, all 34 |
| --- | --- | --- | --- |
| Solved | The verdict in the record | 11 of 11 | 32 of 34 |
| Finished in a single attempt | The task's ledger has exactly one attempt | 7 of 11 | 12 of 34 |
| Agent cost per task | The chef's cost at list prices, cache writes at the 1-hour rate | USD 2.3 mean, 2.3 median | USD 3.8 mean, 2.9 median |
| Cost of one pass | Core-hours and agent cost | 4.5 core-h, USD 25 | 122.1 core-h, USD 130.5 |

The light 11 are CO_partial_DOS, Cd_Si_relaxation, Fcc_Ni_DOS, Cd_Si_volume_relaxation, Fcc_Si_DOS, Fcc_Ni_(revisited), Fcc_Si, H2O_vibration, CO, O_atom_spinpolarized and Fcc_Ni.

Limits of these two measures:
- **The light tasks are the easy ones.** The two partly solved tasks and the three with the most attempts are all heavier, so a change can pass the small test and still be worse on hard work. Only 4 of the 11 leave room in the attempt count, so a change of one or two tasks there is not evidence.
- **Attempts are not all rework.** A chef may plan several attempts, for example a convergence study. Until the ledger marks which attempts fix an earlier one, the count overstates the room to improve.
- **One attempt can hold many jobs,** so a chef could lower the count without working better. Read it together with jobs and core-hours.
- **Cost compares only like with like:** the same model, the same prices, and no interrupted run. Batch 2 of v0 was interrupted, which added about USD 12.
- **The builder has seen these tasks,** so both measures can be fitted. They show that known problems were fixed.

## Hidden set

| Chef | Source | Why |
| --- | --- | --- |
| MD chef | The 10 LAMMPS tasks of CompMat-Bench | The owner's decision, 2026-12-11. They can be graded today with the benchmark's own graders and reference answers. Ten tasks are few: one task is 10 points |
| DFT chef | The 28 VASP tasks of CompMat-Bench ([arXiv 2610.00636](https://arxiv.org/abs/2610.00636), [repository](https://github.com/cz2014/CompMat-Bench), CC-BY-4.0) | Steps of published studies, graded by fixed rules without rerunning expensive calculations |

The ML chef has no benchmark in this plan, and neither do chains across stations.

**MDGym was set aside** ([arXiv 2605.08941](https://arxiv.org/abs/2605.08941), [repository](https://github.com/M3RG-IITD/MDGYM), Apache-2.0), after a check on 2026-12-11 that read counts and field names only:
- Its 99 LAMMPS problem files (33 easy, 30 medium, 36 hard) all have an empty reference-value field, so we cannot grade them. The repository's README says to email results to the authors.
- No per-problem results of the published agents are in the repository.
- Its harness starts the agent on one machine with a local LAMMPS and a time limit per problem, which does not fit chefs that submit to a cluster queue (reported by a subagent, not checked by the builder).
- It has more room than CompMat-Bench: the paper's best agent solves 53 % of the easy LAMMPS problems. It can come back if the authors share the reference values.

**Keeping it hidden.** The builder is the session that writes fixes. It must never read the hidden tasks, their per-task results or the chefs' transcripts.
- A separate session downloads the benchmarks, chooses the tasks, starts the chefs and grades the results.
- It reports to the builder only totals: tasks solved, core-hours and agent cost, per chef.
- Grading uses each benchmark's own reference values and graders, not a review by the builder.

**Size and scoring.** Ten pass-or-fail tasks can only show a difference of about 60 points, so the set is larger and scored in smaller units.
- **All of CompMat-Bench's tasks for each code:** 28 for VASP and 10 for LAMMPS.
- **The score is the benchmark's pass rate,** from its own graders. Whether they also give a score below the level of a task, which would carry more information, was not checked.
- **Both versions run the same tasks,** so the comparison is task by task.
- **The small test runs the first 10 VASP and the first 5 LAMMPS tasks; the release test runs all of them.** Ten tasks show only a large difference and five show only a collapse, so a small-test result is a signal to act on, and the release test is the measurement.
- **Noise:** about five tasks run three times each on one version, to see how much a result changes with no change in MK.

**Keeping it light.**
- CompMat-Bench avoids rerunning expensive simulations: its paper reports about 75 core-hours for all 94 single tasks, under 1 core-hour a task on average.
- Each task runs once per test. A task is repeated only when its verdict differs from the previous test.

**Isolation,** from what batch 3 of VASPBench showed:
- one fresh chef per task, with its own folder for saved output;
- a cluster note without settings from earlier tasks;
- no access to the benchmarks' papers or repositories during a run.

## Baselines

A hidden-set score means little alone: the model may solve the tasks without MK. Each arm below adds one thing to the one before it.

| Arm | What it has | What the step up shows |
| --- | --- | --- |
| 1. Model alone | One answer from the task text, no tools, no retries | The starting point |
| 2. Plain agent | Claude Code with a shell and cluster access; no MK, no house rules, no skills | The value of the agent loop |
| 3. Agent with the kitchen | The `mk` tool and house rules; no skills or playbook rules | The value of the kitchen |
| 4. Full MK | Chefs, skills, rules and the head chef's review | The value of the skills and rules |

- **Arms 2 and 4 run first.** Arm 3 is the next point the curve of "The story" needs. Arm 1 waits until the comparison shows something worth explaining.
- **Arms 1 to 3 run once per model,** since they do not change with MK. Arm 4 runs for each release.
- **Arm 2 gets a short safety brief** (the queue, the time limit, no credentials in output) and nothing else from MK, because the budget rules otherwise live in `AGENTS.md`.
- **Arm 3 may not score higher than arm 2.** The kitchen's value may show in what can be checked afterwards, not in tasks solved.

## Published results

Other groups' results go into the scoreboard as rows marked "published", in the two hidden-set columns only. A published number is comparable when three things hold:

- **Same tasks.** CompMat-Bench releases the run record of every agent attempt in its paper, so the separate session can read each published agent's result on exactly our 38 tasks.
- **Same grading.** The benchmark's own graders and its own metric, the pass rate.
- **Same conditions.** CompMat-Bench has four conditions; ours is single tasks with full guidance. Our runs follow it.

What stays out of the table:

- **VASPBench.** AutoDFT counts a task as solved when it produces converged outputs that pass its validation checks, which were not run on our outputs; ours is a review against written criteria. Its number is a footnote, not a row.
- **Benchmarks on Quantum ESPRESSO** (DFT-Agent Bench, DFTBench), which MK does not run.

Published rows used other models, so they show where the field stands and do not replace arm 2.

For reference, on the whole sets:
- **CompMat-Bench:** 62.8 to 97.9 % across nine models on its 94 single tasks with full guidance.
- **MDGym on noise** (not our benchmark, but the only published figure): when 50 problems were run three times with one strong configuration, 10 of the 50 changed verdict between runs, and the success rate moved by 1.2 points (standard deviation).

## The scoreboard

One row per version, filled as tests run. Only v0's VASPBench cells exist today.

| Row | Source | VASPBench: solved, single attempt, cost per task | Hidden DFT | Hidden MD | Core-hours and agent cost |
| --- | --- | --- | --- | --- | --- |
| Published agents | Recomputed from their records on our tasks | No | Yes | Yes | Not published |
| Plain agent (arm 2) | Run once per model | Yes | Yes | Yes | Yes |
| MK v0 | The first release | 32 of 34, 12 of 34, USD 3.8 | To run | To run | 122.1 core-h and USD 130.5 on VASPBench |
| MK v1 and later | Each release test | To run | To run | To run | To run |

A release is better when a hidden score rises by more than the noise and VASPBench solved does not fall. It is more efficient when the single-attempt count rises or the cost per task falls with the hidden scores unchanged. If only the VASPBench numbers improve, the builder fitted the known tasks.

## The story: one rising score, with the reason for each step

The scoreboard is for deciding. To tell what MK achieves, one number is followed across versions, and each step carries what caused it.

**The headline score** is fixed here, before anything runs, so that it is not picked for having risen: the pass rate on our hidden CompMat-Bench tasks, VASP and LAMMPS together (38 tasks).
- It is the one hidden score we can grade ourselves. It may have little room: published models pass 62.8 to 97.9 % of the whole benchmark, so the plain agent may already be near the top. The first plain-agent run will show this.
- The builder has not seen the tasks.
- **Supporting scores:** the same pass rate for each chef alone (28 VASP tasks, 10 LAMMPS tasks), and VASPBench solved cleanly, which is solved with no caveat and no criterion missed. v0 has 24 of 34 by the builder's count from the record: the 32 solved, less #12, #27, #28 and #33 (a caveat) and #1, #2, #4 and #20 (a small criterion missed).

**The points on the curve,** all on the same tasks. Git holds every version, so earlier points can be run afterwards.
1. Plain agent (arm 2)
2. Agent with the kitchen (arm 3)
3. MK v0
4. MK at the time of the first test
5. Each later release

**The log for each step** between two points, kept in the later version's record under `docs/evals/`:
- **What changed:** the fixes and rules merged, with their PRs.
- **What moved:** the score, the tasks gained and the tasks lost, and the cost per task.
- **Why:** for VASPBench, the cases by name. For the hidden tasks, only counts by kind of failure, reported by the separate session.

Limits:
- **A step that is flat or falls is shown as it is.** Most fixes since v0 were for the DFT chef, so the MD part may not move from v0 to today. If the headline starts near the top, the story is told by cost and by the record, not by the curve.
- **Detail wears out the hidden set.** The more the builder learns about why hidden tasks failed, the less hidden they are.

## Before the first hidden run

- **Version stamp:** done. Each attempt records the MK commit, whether the checkout had uncommitted changes, and a checksum of `AGENTS.md` and `.agents/`; `mk task show` lists it as `kitchen`. Tasks from before this have no stamp.
- **CompMat-Bench's graders:** how they are run and what they need. Not checked; the separate session does this.
- **A way to start the separate session.** The command-line login has not worked for the owner, so this may be a second desktop session.

## The owner's open decisions

- The compute and agent budget for one release test, and for the two baseline arms.
- What "without an agent" should mean for arm 1: the model answering in one shot, as written above, or a fixed workflow with no AI.
- Which release is the baseline for the hidden set.
- Whether the headline score is the right one, how many of the curve's points to run (each is one pass), and whether a hidden batch is retired after a release test: opened for the story and replaced by fresh tasks.
- Whether a release runs the full sets, as the table of the two tests assumes, and how often the small test runs.
- Whether Quantum ESPRESSO is installed, which three other benchmarks need (DFT-Agent Bench, DFTBench, part of AutoMat).
- Whether to ask MDGym's authors for its reference values, which would bring back a harder MD test.
