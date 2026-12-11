# Materials Kitchen

[![CI](https://github.com/RuihaoQiu/materials-kitchen/actions/workflows/ci.yml/badge.svg)](https://github.com/RuihaoQiu/materials-kitchen/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**AI agents that run materials simulations on a real cluster, and a loop that improves them from their own mistakes.**

**[Website](https://ruihaoqiu.github.io/materials-kitchen/)** · [Interactive map](https://ruihaoqiu.github.io/materials-kitchen/kitchen-concept.html) · [Concepts](docs/CONCEPTS.md) · [Benchmark record](docs/evals/vaspbench-v0.md) · [Improvement log](docs/IMPROVEMENTS.md)

Materials Kitchen (MK) is a workspace where AI agents plan, run and check DFT, molecular dynamics and machine-learning-potential calculations. MK records every step, and every result is checked against the outputs. What goes wrong becomes a fix to the kitchen or a rule for the agents. You set the compute allowance and merge every change.

- **On release v0, the agents solved 32 of the 34 VASPBench tasks,** using 122 core-hours. The score has [known limits](#results-so-far).
- **45 tasks are recorded so far,** with 1,461 logged steps, and 56 pull requests are merged (11 December 2026).
- **[One order, start to finish](https://ruihaoqiu.github.io/materials-kitchen/#example)** shows a real task, its review and the three fixes it led to.

## The improvement loop

[![The improvement loop: propose, run, record, review, fix, merge](docs/images/improvement-loop.png)](https://ruihaoqiu.github.io/materials-kitchen/kitchen-concept.html)

1. **Propose.** The builder writes a round of cases (in [docs/cases/](docs/cases/)), each with the checks its review will be judged against, written before anything runs, and a share of the compute. You approve the round and its core-hours.
2. **Run.** The head chef hands each case to a station chef, which plans, prepares, submits within the approved share and tastes the results.
3. **Record.** MK logs every fetch, input, job, read on the cluster and collected file in the task's ledger, with checksums and the core-hours each job actually used. Each chef's report ends with **Kitchen feedback**: what was missing, awkward or broken.
4. **Review.** The head chef checks each result against the checks and the outputs, not the chef's word, and writes `review.md` with findings that each name who acts: the kitchen, a chef, or you.
5. **Fix.** Kitchen problems become code, with a test that fails before the fix. Agent problems become changes to [AGENTS.md](AGENTS.md) or a skill. Each fix goes under Done in [docs/IMPROVEMENTS.md](docs/IMPROVEMENTS.md) with an **Eval** line: what a later round should see the agents do. Problems not fixed yet stay under Open.
6. **Merge.** You review the pull requests and merge them. The next round's cases test the Eval lines.

What keeps the loop honest:
- Checks are written before the run, so a round can't grade itself afterwards.
- MK makes no scientific choice, so a kitchen fix changes how work is run and recorded, never what the science says.
- A report is a claim until someone other than its author has checked it against the outputs.
- You hold the budget and the merge button.

## Results so far

**VASPBench on release v0: 32 of 34 tasks solved, 2 partly solved.** VASPBench is the benchmark of the AutoDFT paper ([arXiv 2605.26179](https://arxiv.org/abs/2605.26179)): 34 VASP tasks, from relaxations to spin-orbit coupling and core-level spectra. Each went to a DFT chef with only the task text and a structure file.

| | Batch 1 | Batch 2 | Batch 3 | All |
| --- | --- | --- | --- | --- |
| Tasks solved | 6 of 6 | 14 of 14 | 12 of 14 | 32 of 34 |
| Jobs | 12 | 24 | 33 | 69 |
| Core-hours used | 7.8 | 53.2 | 61.1 | 122.1 |
| Agent cost (USD, list prices) | 14.4 | 72.2 | 43.9 | 130.5 |

A task counts as solved when the chef recorded `passed` against criteria written before the run, and the head chef agreed after checking the outputs. "Partly solved" counts as not solved.

Limits of this score:
- It is not comparable with AutoDFT's own score, which counts a task once its workflow finishes with converged outputs.
- The reviewer is the same AI session that builds MK.
- Each task was run once, so the spread between runs is unknown.
- The chefs were not fully isolated: a few saw settings or summaries they should not have, and reported it.
- A later version can be fitted to these 34 tasks. A fair test of it needs tasks the builder has not seen.

The [full record](docs/evals/vaspbench-v0.md) lists every task with its verdict, jobs, core-hours and caveats.

**Test rounds.** Before the benchmark, three test rounds ran small orders. [Round 3](docs/cases/round-3.md) ran GaAs bands, Al's equation of state with PBE and with MACE-MP, and Al's thermal expansion. Its reviews led to kitchen fixes ([#47](https://github.com/RuihaoQiu/materials-kitchen/pull/47)) and skill and house-rule changes ([#48](https://github.com/RuihaoQiu/materials-kitchen/pull/48)). For example, MACE-MP gave Al's bulk modulus 25 % below PBE, and the `mlip-choice` skill now warns chefs that universal potentials run soft.

## Who does what

The [interactive map](https://ruihaoqiu.github.io/materials-kitchen/kitchen-concept.html) shows the roles, the improvement and cooking loops, and how MK compares with other agent systems. [Concepts](docs/CONCEPTS.md) explains the idea in words.

| Role | Who | Decides |
| --- | --- | --- |
| **Owner** | You | The goal, the compute allowance for each order, and every change that is merged |
| **Builder** | An AI session working on MK itself | What to test next, and how to fix what the tests found, as pull requests for you to merge |
| **Chef** | An AI agent | Every scientific choice: sources, functional, cutoffs, potentials, protocol, whether a result is good |
| **Kitchen** | MK | Nothing scientific. It fetches data, prepares inputs, runs approved jobs on the cluster and records every step |

## The brigade

Open this project in Claude Code (the desktop app or a plain `claude`) and you are talking to the head chef. It hands each task to a station chef, run as its subagent, agrees each order's compute allowance with you, and checks each result before telling you it is done. It never cooks, so its check is independent. Where the CLI works, you can also start any chef directly with `claude --agent NAME`.

| Chef | Runs as | Station |
| --- | --- | --- |
| Head chef | your session | Your point of contact: splits orders into tasks, runs chains across stations, reviews results; never cooks |
| DFT chef | subagent `dft-chef` | VASP and CP2K: relaxations, electronic structure, reference data |
| MD chef | subagent `md-chef` | LAMMPS: equilibration, production runs, properties |
| ML chef | subagent `ml-chef` | MACE, CHGNet, SevenNet, NEP: choosing, checking and running potentials |

An order that crosses stations becomes a chain of tasks. For example, the DFT chef relaxes silicon with PBE (a = 5.4687 Å) and checks convergence. The ML chef then checks MACE-MP-0 against that value (+0.04 %) and hands the model to the MD chef.

## How a task goes

1. **Order.** You give a chef a goal.
2. **Plan.** The chef writes acceptance criteria and its reasons for each setting, with sources.
3. **Prepare.** It fetches structures with their provenance, then writes the inputs.
4. **Allow.** The chef shows the queues and its time estimate. You set an allowance (queues, time per job, core-hours per task), and the chef submits within it without asking again.
5. **Cook.** MK submits the job to the cluster and collects the outputs.
6. **Taste.** The chef reads the outputs against its criteria and writes the report, including what was not checked.

Every step lands in the task's ledger, with checksums of every file. A failed taste becomes a new attempt with a recorded reason.

## Get started

You need:
- [uv](https://docs.astral.sh/uv/), which installs Python 3.12 if you don't have it
- [Claude Code](https://claude.com/claude-code), as the desktop app or the `claude` CLI, or another agent that reads `AGENTS.md`
- To fetch data: a free Materials Project API key
- To run jobs: an account on a cluster, and licences for the engines you use (VASP and its POTCARs are licensed)

```sh
git clone https://github.com/RuihaoQiu/materials-kitchen.git
cd materials-kitchen
uv sync --locked --all-extras
claude   # or open the folder in the Claude desktop app
```

Then say **"set up the kitchen"**. The head chef follows the [`kitchen-setup`](.agents/skills/kitchen-setup/SKILL.md) skill and takes you as far as you want:

| Level | You add | You can |
| --- | --- | --- |
| 1. Look around | nothing more | browse sources and models, plan tasks, prepare inputs |
| 2. Fetch data | your API keys in `.env` | fetch structures and reference data, saved with provenance |
| 3. Run jobs | an SSH connection to your cluster | have chefs submit jobs within an allowance you set, and collect the results |

You type every key and password yourself; the chef never asks for one in chat. Submitting jobs works on LSF clusters today. On Slurm, MK can list partitions and jobs but can't submit yet.

To set things up by hand, see [install and configure](docs/CONFIGURATION.md). Every `mk` command is in [commands](docs/COMMANDS.md).

## What is connected

- **Sources:** Materials Project, AFLOW, COD, ICSD, NOMAD, Materials Cloud, MPtrj, OpenKIM and NIST potentials, published archives, group folders, and your own uploads (`mk catalog` lists them). Each response is saved with its provenance.
- **Engines:** VASP, CP2K and LAMMPS on the QiMing cluster (LSF), and a MACE CPU runtime. See the [cluster notes](docs/clusters/qiming.md).
- **Models:** metadata from the official MACE, CHGNet, SevenNet and NEP repositories. Weights live only on the cluster ([remote runtimes](docs/REMOTE-RUNTIMES.md)).
- **Skills** in [`.agents/skills/`](.agents/skills/):
  - `vasp-relaxation`, `vasp-static`, `vasp-bands`, `vasp-outcar` and `vasp-errors` for VASP
  - `equation-of-state` for E(V) scans and bulk moduli, with DFT or an ML potential
  - `lammps-log` for LAMMPS, and `ase-log` for ASE runs with machine-learning potentials
  - `mlip-choice` for choosing and checking a pretrained potential
  - `structure-check` for any structure before an engine uses it
  - `general-property-units` for units
  - `taster-review` for the head chef's reviews
  - `kitchen-setup` for setting up a new machine or cluster

## Status and limits

- This repository is the development version, where the loop runs. A user version with only the chefs and the kitchen will be cut from it once the loop has matured.
- The builder is a Claude Code session started by hand. There is no eval runner yet that turns the Eval lines into checks that run after every change.
- Submitting jobs works on LSF clusters only.
- Scientific lessons are kept as rules in the skills, in the format of [docs/PLAYBOOK.md](docs/PLAYBOOK.md). There are three so far, all learned on the benchmark.

## House rules

The rules every chef follows are in [AGENTS.md](AGENTS.md). Claude Code reads them through [CLAUDE.md](CLAUDE.md), and Codex reads them directly. In short:
- No job runs outside the allowance you set, and no change is merged, without your approval.
- Every choice has a reason and a source, or is marked "unverified".
- Credentials never leave `.env`.

## Developing MK

The rules for fixing the kitchen are under "Improving the kitchen" in [AGENTS.md](AGENTS.md): one fix per branch, a failing test first, then:

```sh
uv run pytest            # offline: network access is blocked in tests
uv run ruff check .
```

See [testing](docs/TESTING.md) for coverage and limits.

## License

MIT; see [LICENSE](LICENSE). Some skills adapt material from other projects; see [third-party notices](docs/THIRD_PARTY_NOTICES.md).
