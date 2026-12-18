# Concepts: the kitchen

Materials Kitchen is a kitchen. An AI agent is the chef who cooks in it, and you own the restaurant. The metaphor explains the roles; the code itself uses plain names (`sources`, `engines`, `compute`, `tasks`).

## Who decides what

| Role | Who | Decides |
| --- | --- | --- |
| **Owner** | You | The goal, the budget, whether any job may run, and whether a result is good enough |
| **Chef** | The agent | Every scientific choice: which structures and sources, functional, cutoffs, k-points, potentials, protocols, whether a result looks converged, and what to change next |
| **Kitchen** | MK | Nothing scientific. It fetches what it is asked for, converts formats, enforces the house rules and records facts |

**The kitchen makes no scientific decisions.** `mk prepare` writes a structure and a *draft* template with `<SELECT>` placeholders rather than silently choosing a cutoff; `mk inspect-output` reports a completion marker and says that it does not establish convergence. Reading the rest of an output is tasting, and tasting is the chef's job: the agent searches the output itself (with `vasp-outcar`, `lammps-log` or `ase-log`) and decides what the lines mean. A default hidden in code would be a decision nobody sees. Named presets are acceptable only when the chef selects one explicitly and the task records that choice. Factual checks ("SCF did not converge in 60 steps") are tasting, not deciding.

## The brigade

The kitchen has a head chef and several station chefs. The owner gives orders to the head chef, which is the default role of any session opened in this project (in the Claude desktop app or a plain `claude`). It splits them into tasks, hands each to a station chef as a subagent, brings every job to the owner for approval, and reviews each result before calling it done. The head chef never cooks, so its review stays independent of the cooking. Station chefs cook only their own tasks. Where the CLI works, the owner can also start any chef directly with `claude --agent NAME`.

| Chef | Runs as | Station |
| --- | --- | --- |
| Head chef | any session in this project | Takes orders, runs chains of tasks across stations, passes on allowances, reviews results; never cooks |
| DFT chef | subagent `dft-chef` | VASP and CP2K: relaxations, electronic structure, reference data |
| MD chef | subagent `md-chef` | LAMMPS (GPUMD prepared only): equilibration, production runs, properties |
| ML chef | subagent `ml-chef` | MACE, CHGNet, SevenNet, NEP: choosing, checking and fitting potentials |

The briefs live in `.agents/agents/`; Claude Code finds them through the `.claude/agents` link. Every chef shares the same kitchen, house rules and ledger.

## The cooking loop

| Step | Kitchen station | Commands |
| --- | --- | --- |
| Take an order | Task (the recipe) | `mk task new ID --goal "…"` |
| Fetch from sources | Sources | `mk source ID … --save --task ID` |
| Prepare | Prep station | `mk prepare ENGINE BUNDLE --task ID` (or a file with `--derived-from BUNDLE`), `mk attempt add` for other saved files, then `mk attempt record ID PATH...` for the files the chef writes |
| Choose a device | Appliances | `mk inventory`, `mk remote-inventory` |
| Cook | Remote engines | `mk queues`, `mk attempt estimate TASK …`, `mk preview TASK SCRIPT`, then `mk submit TASK SCRIPT` (LSF or Slurm; within the compute allowance the owner sets) |
| Watch the pot | Scheduler | `mk status TASK`, `mk cancel TASK` |
| Taste | Output inspection | `mk collect TASK FILE...` (with the job report, so the actual use is recorded), `mk inspect-output ENGINE FILE --task ID`; `grep` with the `vasp-outcar`, `lammps-log` or `ase-log` skill; then `mk attempt outcome TASK passed\|failed --note` |
| Change something and recook | A new attempt, starting from the last one's inputs | `mk attempt new ID --change "…" --reason "…" [--use vasp/POSCAR=vasp/CONTCAR] [--use-remote vasp/CHGCAR=vasp/CHGCAR]`; `mk attempt compare ID A B` shows what differs |
| Plate the result | Key numbers, checks and plots | `mk attempt result TASK FILE.json`, then `mk attempt outcome TASK passed\|failed --note "…"` |
| Review | The recipe history | `mk task show ID` |
| Look up an earlier dish | Past tasks with their verdict and cost | `grep` the goals and notes, then `mk task list ID...` for the ones that fit |
| Look in from the dining room | The live page | `mk watch` (the owner follows every step in a browser; view only) |

## The recipe: tasks, attempts and the ledger

```text
<storage>/tasks/<task-id>/
  task.json          goal, constraints, budget
  plan.md            the chef's plan
  decisions.md       the chef's reasoning for each choice
  report.md          the outcome, for the owner
  ledger.jsonl       append-only log of every kitchen action
  code/              the chef's own scripts
  attempts/
    1/  attempt.json  inputs/  outputs/
    2/  attempt.json  inputs/  outputs/    derived_from 1, with change and reason
```

- **Attempt.** One set of inputs to cook. Attempt 1 is created with the task. Every later attempt is a recook: it names its parent, *what* changed and *why*. Without `--from`, the parent is the latest attempt. Each attempt is stamped when it is created with the MK commit, whether the checkout had uncommitted changes, and a checksum of the house rules, chef briefs and skills (`AGENTS.md` and `.agents/`), so a result can be tied to a release. `mk task show` lists the stamp as `kitchen`.
- **Ledger.** Each command run with `--task` appends one line: the time, action, attempt, safe arguments, input and output files with SHA-256 checksums, and any reported result. Files the chef writes itself, such as an INCAR, KPOINTS or a script in `code/`, enter the ledger through `mk attempt record`. Lines are never rewritten. Query-string values and parameters whose names look secret (key, token, secret, password, signature) are kept out of it.
- **Facts versus judgement.** The ledger and attempt records hold facts. The chef's reasoning goes into `decisions.md` and each attempt's `reason`. Reading `mk task show` together with `decisions.md` shows what was cooked, from which sources, and why each change was made.

## House rules

The kitchen enforces these regardless of the chef: bounded HTTPS retrieval (2 MiB, no redirects), credentials only sent to their own source, licensed files presence-checked only, provenance on everything saved, and model weights and scientific execution only on approved remote servers. Running a job will always need the owner's explicit approval. The kitchen cannot tell a command typed by the owner from one run by the chef, so that gate lives in the agent's permission settings, and the ledger records each approval.
