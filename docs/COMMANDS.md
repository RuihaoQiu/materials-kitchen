# Commands

Every command runs as `uv run mk ...` and prints JSON. A `pending` or `failed` status exits with code 1; an error (a refused request, missing configuration) prints `{"status": "error", "error": "..."}` to stderr and exits with code 2, and invalid options print argparse's usage message with code 2.

## Work as a task

A task is the recipe: its goal, the chef's notes, numbered attempts and an append-only ledger of every action run with `--task`.

```sh
uv run mk task new sio2-polymorphs --goal "Compare SiO2 polymorph energies"
uv run mk source mp --param formula=SiO2 --param _limit=5 --save --task sio2-polymorphs
uv run mk prepare vasp BUNDLE --record mp-7000 --task sio2-polymorphs  # into attempts/1/inputs/vasp
uv run mk prepare vasp my-cell.cif --derived-from BUNDLE --task sio2-polymorphs  # a cell you changed
uv run mk attempt add sio2-polymorphs BUNDLE lammps/SiO2.tersoff  # a saved file, such as a potential
uv run mk attempt record sio2-polymorphs attempts/1/inputs  # files you wrote; paths are inside the task
uv run mk attempt record al-eos-mace --from-task al-eos-pbe code/attempt-2/eos_points.dat  # a reference read from another task
uv run mk attempt record tial-screen attempts/1/inputs/structures.extxyz code/build_inputs.py \
  --derived-from TIAL_BUNDLE --derived-from TI_BUNDLE --record mp-1953,mp-72  # made by your script from saved records
uv run mk attempt new sio2-polymorphs --change "ENCUT 520" --reason "forces not converged"
uv run mk attempt new sio2-polymorphs --change "POSCAR = attempt-2 CONTCAR" --reason "restart" \
  --from 2 --use vasp/POSCAR=vasp/CONTCAR
uv run mk attempt new si-bands-pbe --change "non-SCF bands" --reason "band path" \
  --use-remote vasp/CHGCAR=vasp/CHGCAR   # copied on the cluster at submit, never downloaded
uv run mk attempt compare sio2-polymorphs 2 3
uv run mk task show sio2-polymorphs
uv run mk task list al-eos-pbe al-eos-mace  # their verdict and cost; without IDs, every task
```

Each ledger line records the action, its attempt, safe arguments and the SHA-256 of every input and output file. Give `prepare` a saved bundle's folder and it reads the structure from it exactly as the source returned it: `--record` picks one material from a Materials Project response, by its legacy ID (`mp-149`) or the AlphaID form MP now returns (`mp-aaaaaaft`, the same number in base 26; a bundle's provenance lists each AlphaID's legacy form under `legacy_ids`), and `--format` names the ASE format of a saved structure file when its original name does not show it (an uploaded `si.cif` is read as CIF without it). `--replace` rewrites the structure in an attempt already prepared, keeping the files you wrote there, until the attempt is submitted; after that, start a new attempt. When you changed the structure yourself first (a supercell, a conventional cell), give your file and name the bundle with `--derived-from`. `mk attempt add` copies any other saved file into the inputs. When your own script writes the structures (the volumes of an E(V) scan, a supercell series, box tests, spin states, one extxyz of many records), record what it wrote with `mk attempt record ... --derived-from BUNDLE`, once for each bundle it read, and `--record ID,ID` for the Materials Project records the files hold. MK checks each bundle against its provenance and each record against the bundles named (a record no bundle holds, or a named MP bundle holding none of them, is refused), lists the bundles' artifacts as the entry's inputs and the links under `derived_from`; it does not read your files, so the link says where they came from, not that they match. Run folders made from different sources are recorded one call each. A structure the engine builds itself (LAMMPS `create_atoms`) has no saved source; link the bundle its lattice constant came from, if there is one. Each way, the ledger links the input back to its source record, and MK refuses a bundle whose artifact no longer matches its provenance. A new attempt starts from a copy of its parent's inputs, each copy logged against the file it came from; `--use INPUT=OUTPUT` then puts one of the parent's collected outputs in place, and `--empty` starts with nothing. `--use-remote INPUT=OUTPUT` is for large outputs such as CHGCAR or WAVECAR: nothing is downloaded, and `mk submit` copies the output from the parent's run folder into the new one on the cluster, recording its SHA-256 and source in the `submit` entry. A recook keeps its parent's planned remote uses, as it keeps its inputs (not with `--empty`), and `mk attempt new` lists them; a `--use-remote` for the same input replaces the kept one. The input's folder must exist in the inputs when the attempt is made. Submit refuses, before anything changes on the cluster, while the parent's job is still queued or running, when the inputs already hold a file of that name or lack its folder, or when the parent's run folder lacks the file. `mk attempt correct` fixes an attempt's change or reason and keeps the earlier text. `mk attempt compare` lists the input files that differ, with their changed lines, and the outputs that differ by checksum. `mk attempt record`, `mk preview` and `mk submit` take paths from the task's folder (`attempts/1/inputs/vasp/job.lsf`) as well as from where you are, and act on the attempt the path is in unless `--attempt` names another. Secrets in query strings and secret-looking parameters are never written. See [concepts](CONCEPTS.md#the-recipe-tasks-attempts-and-the-ledger).

## Look up earlier tasks

MK lists the facts; the search is yours. Keep the context small: search first, and read only what the search points to. The goals are in `task.json` and the notes are the `.md` files, in `.kitchen/tasks` unless `MATERIALS_STORAGE_ROOT` names another folder.

```sh
grep -ciE "bulk modulus|elastic" .kitchen/tasks/*/{task.json,report.md,review.md,decisions.md} | grep -v ":0$" | sort -t: -k2 -rn | head
uv run mk task list al-eos-pbe al-eos-mace
grep -niE "bulk modulus|elastic" .kitchen/tasks/al-eos-mace/report.md
```

1. Count the matches per file, with the other names of the same thing in the pattern. Try other words if nothing fits.
2. Pick the few tasks that fit, and get their facts: goal, chef, stage, the verdict of the latest judged attempt with the start of its note, the jobs sent, the core-hours used, and how many jobs have no usage on record (their cost is missing from the sum).
3. Find the lines that matter and read the sections around them, with the review's findings on them.

Many matches do not make a task relevant, and a verdict is the chef's, judged against that task's plan.

## Retrieve data

`mk source ID` without options runs a small readiness probe. Add parameters for a real query and `--save` to keep the response with its provenance:

```sh
uv run mk source mp --param formula=SiO2 --param deprecated=false --param _limit=10 \
  --param _fields=material_id,formula_pretty,symmetry,nsites,structure --save
```

This retrieves at most ten existing records; it does not rank stability or establish distinct polymorphs. The output names the saved bundle: its `artifact` file holds the raw response, and `provenance.json` records the source, identifier, time, size and SHA-256. Preserve returned identifiers and units in anything derived from it.

```sh
uv run mk source nomad --save
uv run mk source mptrj --url https://api.figshare.com/v2/articles/23713842 --save
uv run mk source uploads --file my-structure.cif --save
```

- `--param KEY=VALUE` passes source-specific API parameters; providers differ in filters and pagination.
- `--url` selects another artifact on the source's own hosts. Credentialed sources (MP, ICSD) accept only their configured endpoint.
- Responses are capped at **2 MiB**, use HTTPS with inherited proxy/CA settings, and never follow redirects. Large datasets and model weights need a separate, reviewed download.

`uv run mk source-report` probes every public source, saves small samples and writes `provenance/source-connections.json` under the storage root. Read the per-source statuses: completing the run does not mean every source passed.

## Browse pretrained models

```sh
uv run mk models repos
uv run mk models browse mace --limit 3
uv run mk models plan mace --tag RELEASE_TAG --asset EXACT_ASSET_NAME --save
uv run mk models plan mace --tag RELEASE_TAG --asset EXACT_ASSET_NAME --task si-mlip-check
```

These fetch repository metadata only from the official MACE, CHGNet, SevenNet and GPUMD/NEP repositories. A saved plan records an exact selection; it never downloads weights or runs a model. With `--task` the plan is saved in the task's `model-plans/` folder and logged as a `model-plan` entry with its checksum. See [model repositories](MODEL-REPOSITORIES.md).

## Prepare inputs and inspect outputs

```sh
uv run mk prepare vasp structure.extxyz prepared/vasp-run   # structure + draft template
uv run mk inspect-output vasp OUTCAR
uv run mk inspect-nep nep.txt
uv run mk fetch-pinned                                      # pinned CP2K basis/potentials, NEP listing
```

Scaffolds need scientific settings and compatible libraries before use. `inspect-output` reads the whole output, however large, and reports whether the engine's completion marker appears; a completion marker does not establish convergence or valid results. To read the facts in an output, the agent searches it with `grep` and `awk` using the engine's skill: `vasp-outcar` for a VASP OUTCAR, `lammps-log` for a LAMMPS log, `ase-log` for ASE optimizer and MD logs.

## Watch a task

```sh
uv run mk watch                                              # http://localhost:8717/, Ctrl-C stops it
```

`mk watch` serves a page that follows every task while the chefs work: the step each attempt has reached, its plan, where the structure came from, the input files and the reason for each change, the queues it could choose from, the resources chosen, estimated and used, the job's progress and time left, the outputs, the result with its plots and how it was analysed, the verdict, and the attempts that failed. It updates by itself every few seconds. The page is view only and reads what is already on record, so it costs the chefs nothing; you keep giving orders in the chat. It never contacts the cluster: the job's state and progress are those of the chef's last `mk status`, and the page says when that was. Time left follows the job's own pace once it has finished a step, and the chef's estimate before that. It answers only this computer, and never shows a POTCAR. In the Claude desktop app, ask for the "live page" to open it beside the chat.

### The result file

`mk attempt result TASK FILE` takes a JSON file inside the task, best written by the analysis script itself:

```json
{
  "method": "Third-order Birch-Murnaghan fit of TOTEN at 9 volumes",
  "scripts": ["code/fit_eos.py"],
  "values": [
    {"name": "a0", "value": 4.0396, "unit": "Å", "uncertainty": 0.0002,
     "reference": {"value": 4.0389, "source": "Materials Project mp-134"}}
  ],
  "checks": [
    {"name": "k 28 against k 40", "value": 0.12, "limit": "≤ 0.5", "unit": "meV/atom", "passed": true}
  ],
  "plots": [
    {"title": "Energy against volume", "x": "Volume (Å³/atom)", "y": "Energy (eV/atom)",
     "series": [
       {"name": "VASP", "points": [[15.48, -3.7288], [16.47, -3.7453], [17.46, -3.7326]]},
       {"name": "Fit", "style": "line", "points": [[15.48, -3.7288], [16.47, -3.7453], [17.46, -3.7326]]}
     ]}
  ]
}
```

`scripts` are paths from the task's folder. `uncertainty`, `reference`, a check's `unit` and `plots` may be left out; `scripts` and `checks` may be empty lists; a number without a unit has `"unit": ""`. A check that waits on other work, such as another task's result, is pending: give `"value": null, "passed": null` and fill both in with a later result file. A plot holds at most three series, each drawn as `points` (the default) or a `line`; a `null` point breaks a line, so one series can hold all the bands of one spin. The file is at most 1 MiB.

## Cook on the cluster

```sh
uv run mk queues                                             # free capacity per queue or partition
uv run mk attempt estimate al-eos-pbe --minutes 2.2 --basis "attempt 1: 2 s + 0.009 s per k-point" \
  --expect "a0 = 4.04 +- 0.01 A" --steps 13 --progress "grep -rch --include=OUTCAR 'General timing' vasp"
uv run mk preview si-lattice-pbe attempts/1/inputs/vasp/job.lsf
uv run mk submit si-lattice-pbe attempts/1/inputs/vasp/job.lsf --potcar-set potpaw_PBE
uv run mk status si-lattice-pbe --wait 30                   # ask again until the job ends, up to 30 min
uv run mk remote-read si-lattice-pbe -- grep -c "General timing" vasp/OUTCAR   # on record
uv run mk remote-read si-lattice-pbe -- ls -R                # what there is to collect
uv run mk potcar-info si-lattice-pbe potpaw_PBE Si Si_GW     # TITEL and ENMAX only, on record
uv run mk tool-run si-bands-pbe vaspkit --input 303 attempts/1/inputs/vasp/POSCAR   # k-path
uv run mk collect si-lattice-pbe vasp/OUTCAR vasp/OSZICAR vasp/4477901.out   # .out: LSF's job report
uv run mk collect al-eos-pbe 'eos-*/OUTCAR'                  # a pattern, expanded in the run folder
uv run mk attempt outcome si-lattice-pbe passed --note "criteria 1-7 met; a = 5.4687 A"
```

The chef writes the job script; the owner sets an allowance (queues, cores and wall time per job, jobs and core-hours per task) after seeing `mk queues` and the chef's estimate, and the chef runs `submit` and `cancel` within it without asking again. When `collect` brings back LSF's job report (the `-o` file), MK records a `usage` entry: run, CPU and turnaround time, peak memory, and core-hours used next to those requested. On Slurm, `collect` asks `sacct` instead, once the job has ended, and records its run time and core-hours; collect again after the job ends if it warns that the job is still running. `mk task show` lists each attempt's usage and the chef's recorded outcome, which makes the next estimate easier. Each attempt runs in its own folder, `runs/TASK/attempt-N/` under `MATERIALS_REMOTE_ROOT`. `mk remote-read TASK -- COMMAND` reads that folder where it is: it runs one `grep`, `tail`, `head`, `wc`, `ls` or `sha256sum`, with paths inside the folder, no pipes, globs or redirection, and no POTCAR (its TITEL lines are in the `submit` entry), prints the output as plain text followed by the record, and records the command, its exit status, line count and the SHA-256 of its output in the ledger, so a line quoted in `decisions.md` can be checked against the read that produced it.

`mk tool-run TASK TOOL --input LINE FILE...` runs a helper tool the owner listed as `REMOTE_TOOL_<NAME>` (vaspkit, for example) on copies of task files, in a new folder `runs/TASK/tools/N-TOOL/` on the login node, with each `--input` as one line of its stdin, a 120 s limit, and its screen output in `TOOL.log`. A POTCAR the tool wrote is deleted there with only its TITEL lines kept; every other file it made or changed comes back to `code/tool-runs/N-TOOL/`, checked against its checksum on the cluster. The ledger's `tool-run` entry holds the tool, its path, the input lines, the input and output checksums and the exit status. Listing a tool is the owner's approval to run it; there is no prompt per run.

In zsh, an unquoted `$files` holding space-separated names stays one argument, so `mk collect TASK $files` fails with "must be a plain path". Use an array (`files=(a/OUTCAR b/OUTCAR)`) or `${=files}`, or give `collect` a quoted pattern.

## All commands

| Command | Purpose |
| --- | --- |
| `mk catalog` | Sources, engine backends and model repositories with their settings |
| `mk settings` | Each setting `.env.example` names, and whether it is set in the environment, in `.env`, or not at all; never its value |
| `mk source ID [--param K=V] [--url URL] [--file NAME] [--save]` | Probe or query a source, or read a file from a configured folder |
| `mk source-report` | Probe all public sources and write a connection report |
| `mk models repos` / `browse REPO` / `plan REPO ... [--save]` | Model repository metadata and selection plans |
| `mk init` | Create the storage layout |
| `mk task new ID [--goal TEXT]` / `task show ID` | Create a task with attempt 1 / summarize its attempts |
| `mk task drop ID --reason TEXT` | Mark a task the owner stopped, with the reason; the live page lists it under Stopped. Nothing is deleted |
| `mk attempt new TASK --change TEXT --reason TEXT [--from N] [--use INPUT=OUTPUT] [--use-remote INPUT=OUTPUT] [--empty]` | Recook: a new attempt starting from a copy of the parent's inputs, optionally with parent outputs in place (`--use`) or copied on the cluster at submit (`--use-remote`) |
| `mk attempt correct TASK [--attempt N] [--change TEXT] [--reason TEXT]` | Fix an attempt's change or reason; the earlier text is kept |
| `mk attempt compare TASK A B` | Input files that differ, with changed lines, and outputs that differ |
| `mk attempt add TASK BUNDLE NAME [--attempt N]` | Copy a saved bundle's file into the attempt's inputs as NAME (never over an existing file), linked to the bundle in the ledger |
| `mk attempt record TASK PATH... [--attempt N] [--from-task OTHER] [--derived-from BUNDLE]... [--record ID[,ID...]]` | Log files you wrote inside the task (INCAR, KPOINTS, scripts) with their checksums, against the attempt their path is in (else the latest). With `--from-task`, the paths are in another task, logged as a reference this task reads (`from_task` in the entry). With `--derived-from`, the files were made from those saved bundles, each checked against its provenance and logged as an input; `--record` names the Materials Project records of those bundles the files hold (`derived_from` in the entry) |
| `mk watch [--port N]` | Serve the live page of the tasks on this computer until stopped; view only |
| `mk fetch-pinned` | Cache pinned, checksum-verified public input files |
| `mk check [--online]` | Fixture-only local checks; `--online` also probes every source |
| `mk inventory` / `remote-inventory` | Engine visibility on this host / the cluster |
| `mk scheduler [--job-id ID]` | Read-only Slurm partition or LSF queue list, or one job's status |
| `mk queues` | Free nodes and cores, waiting jobs and run limit of every LSF queue or Slurm partition open to the account (a partition that is not up is left out) |
| `mk preview TASK SCRIPT [--attempt N]` | What a job script asks for (queue, cores, wall time, core-hours) next to its queue's free capacity, the core-hours the task's jobs have requested and used so far, and the jobs whose use is not counted yet because their LSF report was not collected, with warnings (among them any VASP input VASP could not read: KPOINTS line 2 not a count, a mesh without three whole divisions, a list with too few points, a POSCAR with too few positions, a `POTCAR.spec` not in the POSCAR's species order, an INCAR line without `=`), also when no estimate is on record or it is longer than the wall time. Sends nothing to the cluster; every queue's free capacity goes into the ledger |
| `mk attempt estimate TASK --minutes N --basis TEXT --expect TEXT [--steps N --progress COMMAND] [--attempt N]` | Record what the chef expects before the job runs: run time, what it rests on, and the result. `--progress` is a read (as in `mk remote-read`) whose lines start with the number of steps done; MK adds them up at each `mk status` poll while the job runs |
| `mk submit TASK SCRIPT [--potcar-set SET] [--attempt N]` | Read the job script's queue, cores and wall time: LSF's `#BSUB -q/-n/-W`, or Slurm's `#SBATCH --partition`, `--ntasks` (times `--cpus-per-task`, if given) and `--time`, from the lines before the first command, as Slurm reads them. All are required; a script that spreads tasks over `--nodes` must still give `--ntasks`. Then copy the attempt's inputs to `runs/TASK/attempt-N/`, build POTCARs there from every `POTCAR.spec` in one remote command, run `bsub` or `sbatch`, and record the job ID. The output starts with the job ID and shows each distinct set of POTCAR TITEL lines once; the `submit` entry lists every folder's POTCAR. `__pycache__` folders, `.pyc` and `.DS_Store` files in the inputs are removed first and listed. Within the owner's allowance, or with their approval |
| `mk status TASK [--wait MINUTES]` / `mk cancel TASK` | Scheduler state of the attempt's job, with the state (`PEND`, `RUN`, `DONE`, `EXIT`, or null once the scheduler has forgotten the job) as its own field; `--wait` asks every 30 s until the job ends, up to MINUTES, asks again after a scheduler read that fails or times out, and says whether it `ended` / kill the job (cancel needs the owner's approval) |
| `mk remote-read TASK [--attempt N] -- COMMAND [ARG...]` | Run one `grep`, `tail`, `head`, `wc`, `ls` or `sha256sum` in the attempt's run folder, paths inside it only and never a POTCAR; prints the output as plain text, then the record of the command, exit status and output checksum. A search that finds nothing is reported, not refused |
| `mk potcar-info TASK SET ELEMENT...` | Grep only the `TITEL` and `ENMAX` lines of the named library POTCARs on the cluster, to choose a variant and ENCUT before submitting; recorded in the ledger. Nothing else of a POTCAR is read |
| `mk tool-run TASK TOOL [--input LINE]... FILE...` | Run a helper tool listed as `REMOTE_TOOL_<NAME>` on copies of task files in `runs/TASK/tools/N-TOOL/`; POTCARs it wrote are deleted there (TITEL kept), other new files come back to `code/tool-runs/N-TOOL/` with checksums. Listing the tool is the owner's approval |
| `mk collect TASK FILE...` | Copy named files from the run folder into the attempt's `outputs/`, with checksums. A name with `*` (`'eos-*/OUTCAR'`, quoted) is expanded in the run folder and the matches are logged; an LSF job report among them records the job's actual use (on Slurm, `sacct` gives it once the job has ended). Files the run folder does not have are listed under `missing` and the rest are still collected; a job report collected before LSF finished writing it gives a warning to collect it again |
| `mk attempt result TASK FILE [--attempt N]` | Keep the attempt's result from a JSON file the chef's analysis wrote: key numbers, checks, plots and method (format below). MK checks the form, not the science; a later result replaces the one shown |
| `mk attempt outcome TASK passed\|failed --note TEXT [--attempt N]` | Record the chef's verdict on an attempt against the plan's criteria; a later verdict is shown, the earlier kept. `passed` means the result can be trusted; a method that misses its reference is a finding for the note |
| `mk prepare ENGINE INPUT (NEW_DIR \| --task ID) [--record ID] [--format FMT] [--derived-from BUNDLE] [--replace]` | Write a structure and draft input scaffold from a structure file or a saved bundle; `structure` as ENGINE writes only `structure.extxyz`, for a Python or ASE script |
| `mk inspect-output ENGINE FILE` / `inspect-nep FILE` | Inspect output markers / a NEP model header |

`source --save`, `prepare` and `inspect-*` accept `--task ID [--attempt N]` to record the action in that task's ledger.

## Storage

Artifacts live under the storage root (`.kitchen/` by default, ignored by Git):

| Directory | Contents |
| --- | --- |
| `raw/` | Original retrieved files as bundles with `provenance.json` |
| `prepared/` | Converted structures, input scaffolds and transformation records |
| `models/` | Model selection plans; checkpoint weights stay on remote servers |
| `results/` | Outputs and reports |
| `tasks/` | Recipes: goal, notes, attempts and the action ledger |
| `provenance/` | Connection reports and evidence |
| `cache/` | Disposable tooling cache |
| `uploads/` | Default upload folder (create it before use) |

Git holds the code, dependency lock, empty credential template and tests. It never holds credentials, environments, downloaded data or model artifacts.
