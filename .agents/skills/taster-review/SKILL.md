---
name: taster-review
description: Review a Materials Kitchen task when the owner asks, or as the head chef checking a finished task - its record, plan, decisions, inputs, outputs and report - against the house rules, the procedure and output skills and the science, and write review.md with a verdict and findings that each name who should act. Use for a review of a plan or inputs before a run, or of results after one.
---

# Reviewing a task

A review answers one question for the owner: can this task go ahead (before a run), or do its results hold (after one)? Work through the sections below in order, skipping what does not apply to the stage, then write `review.md`. Only the owner's request, or the head chef's check of a finished task, starts a review.

## 0. Scope

Read `mk task show TASK`, then `plan.md`, `decisions.md`, `report.md`, the ledger, the inputs of the attempt under review and any collected outputs. Note the stage (before or after a run) and the attempt. Change no file except `review.md`, and never run a calculation or submit a job.

You may make quick read-only checks yourself: compare checksums, parse a structure, count symmetry operations, search an output with its skill. Say which you ran and what they showed.

## 1. The record

The kitchen's promise is that every result can be traced. Check:

- Every input file and script has a `record` entry in the ledger, and no recorded file has changed since. This prints each recorded file as `ok`, `CHANGED` or `missing`, and each unrecorded file in the task's `code/` and inputs as `UNRECORDED` (replace `TASK`; outputs still on the cluster show as `missing`):

```sh
cd .kitchen && python3 - TASK <<'EOF'
import hashlib, json, pathlib, sys
task = pathlib.Path("tasks") / sys.argv[1]
latest = {}
for line in open(task / "ledger.jsonl"):
    for item in json.loads(line).get("outputs", []):
        if "sha256" in item:
            latest[item["path"]] = item["sha256"]
for path, digest in sorted(latest.items()):
    file = pathlib.Path(path)
    now = hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None
    print("missing" if now is None else "ok" if now == digest else "CHANGED", path)
written = [*task.glob("code/**/*"), *task.glob("attempts/*/inputs/**/*")]
for file in sorted(f for f in written if f.is_file() and "__pycache__" not in f.parts):
    if str(file) not in latest:
        print("UNRECORDED", file)
EOF
```

- The structure traces to a saved source (a `prepare` from the bundle, or `--derived-from`), and the record used is the one the plan names. A bundle's `requested_ids_not_returned` means a requested material did not come back at all; the report should say so. MP's AlphaID form (`mp-aaaaaaft` for `mp-149`) is the same material and is not listed there.
- Each attempt after the first was made with `mk attempt new --change --reason`, and its change matches what `mk attempt compare TASK PARENT N` shows differs. A mismatch the chef fixed later shows as a `correct` entry in the ledger.
- An input taken with `--use-remote` (a CHGCAR, a WAVECAR) never appears in the local inputs: its source attempt, output and SHA-256 are under `remote_inputs` in that attempt's `submit` entry (with `origin_attempt` when the source had itself taken the file remotely), and the source attempt's job had ended (its outcome or usage is recorded).
- A line from an output still on the cluster that `decisions.md` or `report.md` relies on has a `remote-read` entry in the ledger for the command that produced it; read it again with `mk remote-read` and compare the output's SHA-256 if the line decides a criterion.
- Each finished attempt has an `outcome` whose verdict and note agree with the outputs and the plan's criteria, and a `usage` entry if the job ran on the cluster.

## 2. The plan

- `plan.md` starts with `Chef: NAME`, states the question and the observable, and has acceptance criteria with numbers.
- The criteria were written before the run: a `record` of `plan.md` comes before the first `submit` in the ledger. If `plan.md` was recorded again after the run, compare the criteria; ones added after the results were seen do not count as acceptance.
- The engine, the system and the budget are ones the owner chose. A missing allowance, or a job outside it that the owner did not approve, is a finding.

## 3. The decisions

- Every scientific setting in the inputs has a row in `decisions.md`, and the input file says the same value as the row.
- Each row gives evidence: a source (paper, database record, documentation, an earlier task) or "unverified". A recalled value presented as checked is a finding. Where you can, check one or two cited sources yourself.
- The justification holds. A stated reason contradicted by a check you can make (as in task `si-lattice-pbe`, where a structure was "far below" a symmetry tolerance by one decade) is a finding even if the setting may still work.

## 4. The procedure skills

Walk the checklist of each procedure skill that applies against the inputs, and cite its section in the finding: `structure-check` for every structure, `vasp-relaxation`, `vasp-static` or `vasp-bands` for the matching VASP calculation, `equation-of-state` for an E(V) fit, `mlip-choice` for a pretrained potential, and any other procedure skill whose description matches the task. After a failed run, check that the recook followed `vasp-errors` (or the matching engine's guidance): one change, with its reason.

## 5. The outputs (after a run)

- Check every claim in `report.md` against the output itself, using its output skill: `vasp-outcar`, `lammps-log` or `ase-log`. Quote the command and the lines.
- A completion marker or the scheduler's "Done" is not convergence. Check electronic and ionic convergence, or equilibration and sampling, separately.
- For each acceptance criterion, state met, not met, or not checkable, with the line that shows it.

## 6. The science

- **DFT.** Functional, pseudopotentials, cutoff, k-points, smearing, spin and cell size suit the property claimed.
- **MD.** Ensemble, timestep, thermostat, cell size, equilibration and sampling windows, and independent runs suit the claim. A transport claim needs a justified fit window and an uncertainty.
- **ML potentials.** The model and version suit the compositions and configurations, its training functional matches what it is compared with, and its errors are known for the property that matters, not only for energies.
- **Comparable energies.** Every energy in one difference (formation, reaction, adsorption, defect, phase stability) comes from converged runs with the same functional, pseudopotentials, cutoff, k-point density and smearing, or the same model and version. Flag any term from an unconverged run, another setting or another method.
- **Precision.** The digits reported are supported by convergence evidence. Without a convergence test, a value is numerical resolution at those settings, not accuracy.
- **Units.** Numbers compared across codes are in the same units (`general-property-units`).
- **Literature.** A reference value is traced to its source or marked unverified.

## 7. The playbook rules

The rules under "Rules from experience" in the skills are what earlier tasks taught ([docs/PLAYBOOK.md](../../../docs/PLAYBOOK.md)). This lists them all, run from the project folder:

```sh
grep -nE '^### |Applies when' $(grep -l '^## Rules from experience' .agents/skills/*/SKILL.md)
```

For each rule whose "Applies when" fits this task, look for what its "Check" line names, in the plan and inputs before a run or the outputs and report after one. Give it one mark, with the evidence:

- **followed:** the check is there.
- **prevented a mistake:** followed, and the record shows the result would have been wrong without it. Say what shows that.
- **not followed:** the check is missing. This is also a finding, unless `decisions.md` gives a reason that holds.
- **wrong:** following it gave a worse result, or this task's evidence contradicts it. This is also a finding.

A task can be older than a rule. The attempt's `attempt.json` names the commit it was made with (`kitchen`), and `git show COMMIT:.agents/skills/SKILL/SKILL.md` shows what the chef could read. Mark a rule added later **too new**; it is not a finding.

## Write review.md

Write it in the task folder, in this shape, then record it with `mk attempt record TASK PATH`:

```markdown
Reviewer: head chef (review of CHEF's attempt N, before the run | after the run), DATE

# Review: TASK, attempt N

Scope: the files read, the stage, and that nothing else was changed or run.

## Verdict

Before a run: ready / ready after small fixes / not ready.
After a run: supported / partly supported / not supported.
Two or three sentences on why, naming the findings that decide it.

## Findings, most consequential first

### 1. What is wrong, in a few words (who acts: CHEF or owner)

- The evidence, with file and line (`INCAR:13`, `decisions.md:21`) or the command and output line.
- The consequence for the result.
- The proposed change or check.
- Cause: brief, skill, kitchen, cluster or agent.

## Rules

| Rule (skill) | Mark | Evidence |
| --- | --- | --- |

## Proposed rules

## What I checked

## What I could not check

## Kitchen feedback
```

For each finding, say whether it is a demonstrated flaw or a detail the record leaves open, and mark any behaviour you recall rather than checked as "unverified". A finding the owner must decide (scope, cost, an extra run) names the owner, not a chef.

The cause says where a fix belongs. Choose one:

- **brief:** the order, the house rules or the chef's brief left it open or said it wrongly.
- **skill:** the guidance for this work is missing or wrong.
- **kitchen:** MK's code.
- **cluster:** the queue, the build or the storage.
- **agent:** the guidance was there and the chef, or an earlier review, did not follow it.

Under **Rules**, write "None applies" if none does. Under **Proposed rules**, give at most two, each with the six fields of `docs/PLAYBOOK.md`, and only for a lesson another task could meet again; "None" is a good answer. It becomes a rule only when the owner adds it to the skill.

Under **Kitchen feedback**, list anything in MK that got in the way, not scientific findings. The owner can send it to MK's maintainers.

Draws on the [AtomisticSkills peer-review skill](https://github.com/learningmatter-mit/AtomisticSkills/blob/0aee5ec716616344a5420af74a6c43cf92fdc9ce/skills/general-peer-review/SKILL.md) (MIT), rewritten for MK's tasks and records.
