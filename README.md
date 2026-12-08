# Materials Kitchen

[![CI](https://github.com/RuihaoQiu/materials-kitchen/actions/workflows/ci.yml/badge.svg)](https://github.com/RuihaoQiu/materials-kitchen/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Materials Kitchen (MK) is a kitchen for AI agents doing computational materials science. You own the restaurant; the agents are the chefs; MK is the kitchen they cook in.

[![Owner, chefs and kitchen](docs/images/kitchen-map.png)](https://ruihaoqiu.github.io/materials-kitchen/kitchen-concept.html)

Click the picture for the [interactive version](https://ruihaoqiu.github.io/materials-kitchen/kitchen-concept.html), with the cooking loop and how MK compares with other agent systems. [Concepts](docs/CONCEPTS.md) explains the idea in words.

| Role | Who | Decides |
| --- | --- | --- |
| **Owner** | You | The goal, the budget, and every job that runs |
| **Chef** | An AI agent | Every scientific choice: sources, functional, cutoffs, potentials, protocol, whether a result is good |
| **Kitchen** | MK | Nothing scientific. It fetches data, prepares inputs, runs approved jobs on the cluster and records every step |

## The brigade

Open this project in Claude Code (the desktop app or a plain `claude`) and you are talking to the head chef. It hands each task to a station chef, run as its subagent, brings every job to you for approval, and checks each result before telling you it is done. It never cooks, so its check is independent. Where the CLI works, you can also start any chef directly with `claude --agent NAME`.

| Chef | Runs as | Station |
| --- | --- | --- |
| Head chef | your session | Your point of contact: splits orders into tasks, runs chains across stations, reviews results; never cooks |
| DFT chef | subagent `dft-chef` | VASP and CP2K: relaxations, electronic structure, reference data |
| MD chef | subagent `md-chef` | LAMMPS: equilibration, production runs, properties |
| ML chef | subagent `ml-chef` | MACE, CHGNet, SevenNet, NEP: choosing, checking and running potentials |
| Taster | subagent `taster` | A fresh reviewer with no other context, for results that matter most; never cooks |

An order that crosses stations becomes a chain of tasks. For example, the DFT chef relaxes silicon with PBE (a = 5.4687 Å) and checks convergence. The ML chef then checks MACE-MP-0 against that value (+0.04 %) and hands the model to the MD chef.

## How a task goes

1. **Order.** You give a chef a goal.
2. **Plan.** The chef writes acceptance criteria and its reasons for each setting, with sources.
3. **Prepare.** It fetches structures with their provenance, then writes the inputs.
4. **Approve.** The chef shows the queues, its time estimate and `mk preview`. You pick the queue and approve that one job.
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
| 3. Run jobs | an SSH connection to your cluster | have chefs submit jobs you approve, and collect the results |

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
  - `taster-review` for the taster
  - `kitchen-setup` for setting up a new machine or cluster

## House rules

The rules every chef follows are in [AGENTS.md](AGENTS.md). Claude Code reads them through [CLAUDE.md](CLAUDE.md), and Codex reads them directly. In short:
- No job runs without your approval.
- Every choice has a reason and a source, or is marked "unverified".
- Credentials never leave `.env`.

## Improving the kitchen

Chefs end each report with **Kitchen feedback**, and each item goes into [docs/IMPROVEMENTS.md](docs/IMPROVEMENTS.md). Fixes land on a branch with a failing test first.

```sh
uv run pytest            # offline: network access is blocked in tests
uv run ruff check .
```

See [testing](docs/TESTING.md) for coverage and limits.

## License

MIT; see [LICENSE](LICENSE). Some skills adapt material from other projects; see [third-party notices](docs/THIRD_PARTY_NOTICES.md).
