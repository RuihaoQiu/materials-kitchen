# Materials Kitchen

[![CI](https://github.com/RuihaoQiu/materials-kitchen/actions/workflows/ci.yml/badge.svg)](https://github.com/RuihaoQiu/materials-kitchen/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**AI agents that plan, run and check materials simulations on your cluster, with every step on record.**

Materials Kitchen (MK) is a workspace where AI agents run DFT, molecular dynamics and machine-learning-potential calculations for you. You say what you want to know and how much compute it may use. The agents choose the method and settings and give a reason for each choice. They submit the jobs, read the outputs and report what the results support. MK records every input, job and result, so you can check any step later.

## Follow every step

![How a task runs: plan, structure, input, resources, run, results, analysis](docs/images/live-steps.svg)

`uv run mk watch` opens a [live page](docs/COMMANDS.md#watch-a-task) in your browser. It shows the seven steps of every task while the agents work: the plan, the structure, the inputs, the resources, the run, the results and the analysis. The animation above was drawn from the recorded numbers of a real task, the lattice constant and bulk modulus of aluminium.

## Who decides what

| Role | Who | Decides |
| --- | --- | --- |
| **Owner** | You | The question, the compute allowance, and whether a result is good enough |
| **Chefs** | AI agents: a head chef, and DFT, MD and ML chefs | Every scientific choice, each with a reason and a source |
| **Kitchen** | The `mk` tool | Nothing scientific. It fetches, prepares, submits and records |

The head chef is the agent you talk to. It splits your order into tasks and hands each one to a station chef. It also reviews every result against the outputs before telling you it is done. See [concepts](docs/CONCEPTS.md) for how a task goes.

## Get started

You need [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code).

```sh
git clone https://github.com/RuihaoQiu/materials-kitchen.git
cd materials-kitchen
uv sync --locked --all-extras
claude   # or open the folder in the Claude desktop app
```

Then say **"set up the kitchen"**. The head chef takes you as far as you want:

| Level | You add | You can |
| --- | --- | --- |
| 1. Look around | nothing more | browse sources and models, plan tasks, prepare inputs |
| 2. Fetch data | your API keys in `.env` | fetch structures and reference data, saved with their source |
| 3. Run jobs | an SSH connection to your cluster | have chefs submit jobs within an allowance you set |

You type every key and password yourself. Running jobs also needs licences for the engines you use, such as VASP. To set things up by hand, see [install and configure](docs/CONFIGURATION.md).

## Give an order

Ask the head chef the way you would ask a colleague:

- "What is the PBE lattice constant and bulk modulus of aluminium? Use VASP."
- "Relax the Ni(111) surface and give me its surface energy."
- "Check whether MACE-MP gets the Ti–Al formation energies right, then screen these structures with it."

For an order that needs jobs, the head chef asks you for an allowance: which queues, how many cores and how much time per job, and how many jobs and core-hours per task. It shows the free capacity and its own estimate first. The chefs then submit within that allowance without asking again. Anything outside it waits for your yes.

## What a task leaves behind

Each task has a folder under `.kitchen/tasks/`:

| File | What it holds |
| --- | --- |
| `plan.md` | The goal, the acceptance criteria written before any run, and your allowance |
| `decisions.md` | Every choice, with its reason and source, or "unverified" |
| `attempts/N/` | Each attempt's inputs and collected outputs, and what changed from the one before |
| `ledger.jsonl` | Every command, with checksums of the files it read and wrote |
| `report.md` | What the results show, what was checked and what was not |
| `review.md` | The head chef's check of the report against the outputs |

`uv run mk task list` lists the tasks with their verdict and cost. A later task can use an earlier one's measured cost as the basis of its estimate.

## What is connected

- **Engines:** VASP, CP2K and LAMMPS on an LSF or Slurm cluster, and MACE on CPU ([cluster guide](docs/clusters/GUIDE.md)).
- **Sources:** Materials Project, AFLOW, COD, ICSD, NOMAD, OpenKIM and others; `uv run mk catalog` lists them.
- **Models:** MACE, CHGNet, SevenNet and NEP ([remote runtimes](docs/REMOTE-RUNTIMES.md)).
- **Skills:** 13 guides the chefs read before they work, in [`.agents/skills/`](.agents/skills/). Some end with rules learned from earlier tasks ([playbook](docs/PLAYBOOK.md)).

## Limits

- The agents run in Claude Code. Other agents that read `AGENTS.md` may work, but are untested.
- Jobs have run on one LSF cluster. Slurm submission is tested only against a stand-in scheduler.
- The kitchen checks formats, records facts and enforces your allowance. It does not check the science: that is the chefs' and the head chef's job, and yours.
- The agents can be wrong. Every choice in `decisions.md` has a source you can check, and each report says what was and was not checked.

## More

- [Concepts](docs/CONCEPTS.md): the roles, the brigade and how a task goes.
- [Commands](docs/COMMANDS.md): every `mk` command.
- [AGENTS.md](AGENTS.md): the house rules every chef follows.
- [A worked example](docs/cases/tial-filter.md): an ML potential screens 1013 Ti–Al structures and DFT checks the best of them.

MIT licence; see [LICENSE](LICENSE) and the [third-party notices](docs/THIRD_PARTY_NOTICES.md).
