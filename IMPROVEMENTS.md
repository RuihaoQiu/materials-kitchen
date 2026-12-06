# Improvements

The to-do list and record of fixes for both halves of the system: the **kitchen** (MK's code) and the **agent** (its instructions in `AGENTS.md`, `docs/` and skills). See the "Improving the kitchen" rules in [AGENTS.md](AGENTS.md).

1. Using MK on a task, note any friction in the task's `report.md` and add it here under **Open**.
2. Fix it in a separate builder session on a branch: kitchen problems get code plus a test that fails before the fix; agent problems get a change to `AGENTS.md`, `docs/` or a skill.
3. When the PR is merged, move the item to **Done** with the date and PR, and add an **Eval** line: what a future end-to-end check of the agent and kitchen should verify.

## Open

### Kitchen

- [ ] Searches the agent runs on the remote server leave no record. Add a recorded, read-only remote search (for example `mk remote-read --task T -- grep ...`): only `grep`, `tail`, `head`, `wc` and `ls`, only in the task's remote folder, with strict SSH host-key checking, logging the command and a checksum of its output. Needs cluster access.
- [ ] `mk submit` and `mk cancel` support LSF only. Add Slurm (`#SBATCH` lines, `sbatch`, `scancel`) when a Slurm cluster is connected.
- [ ] CP2K and GPUMD outputs (including NEP training's `loss.out`) have no skill like `vasp-outcar`. Write one when a task first produces a real output, and test its commands against that output.
- [ ] Attempts can't be compared: `mk task show` lists them but not what differs in their inputs and results.
- [ ] `source_report.py` is more complicated than its job needs.
- [ ] `models.py` has its own HTTP downloader instead of using the bounded one in `sources/http.py`.
- [ ] An MP bundle's `provenance.json` gives the identifier "custom API query"; the requested `material_ids` appear only in the ledger, so the bundle alone doesn't say which material it holds. (Found in task batio3-tetragonal-relax.)
- [ ] Extracting a structure from a saved MP bundle needs a hand-written script. MK could offer this format conversion, recorded in the ledger. (batio3-tetragonal-relax)
- [ ] No `mk` command shows which settings are configured; `mk catalog` lists setting names but not whether each is set. (batio3-tetragonal-relax)
- [ ] COD didn't respond (ReadTimeout), and the COD connector can only fetch a CIF by ID, not search by formula. (batio3-tetragonal-relax)
- [ ] An MP query with `material_ids=mp-149` returned a record whose `material_id` is `mp-aaaaaaft`. MK doesn't note or map the change of ID, so the bundle and the requested ID disagree with no explanation. (si-lattice-pbe)
- [ ] `mk prepare vasp` rewrites the POSCAR in Cartesian coordinates and leaves an `INCAR.template` next to the chef's INCAR; the template is noise once INCAR exists. (si-lattice-pbe)
- [ ] `mk attempt new` creates an empty `inputs/`. A restart means copying the parent's inputs and its CONTCAR → POSCAR by hand, and the ledger doesn't link the new POSCAR to the parent's output. (si-lattice-pbe)
- [ ] `mk collect` needs exact file names, and MK can't list a run folder, so the chef falls back to a raw `ssh ls`. (si-lattice-pbe)
- [ ] `mk models plan` has no `--task`; the plan file lands in `.kitchen/models/plans/` and `mk attempt record` refuses it as outside the task, so it must be copied into the task by hand to reach the ledger. (si-mlip-check)
- [ ] `mk models browse` fails with a bare "GitHub metadata returned HTTP 429" on unauthenticated API calls, with no hint about a token setting or retrying. (si-mlip-check)
- [ ] A potential file saved by `mk source nist --save` must be copied into the attempt's inputs by hand; `mk attempt record` then logs its checksum but not the bundle it came from. MK could place a saved artifact into inputs with a `derived_from` link. (cu-eam-md)
- [ ] `mk prepare lammps` writes `in.lammps.template` next to the chef's own input, and its data file has no `Masses` section (fine for eam/alloy, which sets masses, but not for other pair styles). (cu-eam-md)
- [ ] The NIST connector saves IPR pages as raw HTML; the computed reference properties (a0, E_coh, Cij) needed for acceptance criteria can only be pulled out by ad-hoc parsing. (cu-eam-md)
- [ ] `mk attempt new` can't correct its `--change` text once written. Attempt 4's says `-W 0:15`, but the job was submitted with `-W 0:05`; the fix can only be a note in `decisions.md`, and the ledger keeps the wrong text. (si-lattice-pbe)
- [ ] No `mk` command records an attempt's outcome: every ledger entry has `"result": null`, so whether an attempt passed its acceptance criteria lives only in `report.md` prose. (si-lattice-pbe)
- [ ] `mk prepare` has no engine for a plain structure file used by a Python/ASE script (for an MLIP run). The chef copies another task's POSCAR into inputs by hand; the ledger links it to its origin only through an equal checksum. (si-mlip-check)
- [ ] `mk preview` compares a job with queue-wide totals only (`v3-64`: 2036 free cores but 5213 pending jobs), so it can't say whether a 4-core, 15-minute job would start soon. (si-mlip-check)
- [ ] `mk submit` uploads and records everything under `inputs/`, including `__pycache__/*.pyc` left by a local compile check; it doesn't skip caches or other junk files. (si-mlip-check)
- [ ] Actual resource use isn't recorded: `mk status` shows the run time, but nothing writes it or the core-hours used to the ledger next to the submit's estimate, so the chef reads LSF's `.out` by hand to compare. (si-mlip-check)

### Agent

- [ ] Lessons don't carry across tasks. Something learned in one task (for example, which functional suits a material) is lost unless it is written into a skill or doc. Design a reviewed way to keep lessons, each citing the task it came from.
- [ ] `docs/clusters/qiming.md` doesn't say which CPU each queue has, and LSF's host-model label can't tell (it reports `Intel_E5` for the EPYC 9654 node). Needed to match builds to queues. (cu-eam-md)

## Done

### Kitchen

- [x] 2026-12-06 Lessons from the brigade's first test tasks (`si-lattice-pbe`, `cu-eam-md`). `docs/clusters/qiming.md` now names the LAMMPS build for each queue (`-il` for `38`, `-e5` for `v3-64`, with CCSE's test job), the first finished VASP and LAMMPS runs and their timings, v3-64's 1440 h run limit, the unreliable host-model label, the `scp -O` need, and the Si POTCAR TITEL. The `vasp-relaxation` skill warns that a negative EDIFFG is met at once when symmetry makes every force zero, so a cell relaxation can stop unrelaxed (PR #23)
  - Eval: asked to relax a high-symmetry cell (diamond Si, fcc Cu) with ISIF 3, the agent uses a positive EDIFFG or otherwise shows the cell moved; asked to run LAMMPS on `v3-64`, it loads `lammps/2022.6_oneapi-e5` without trial and error.
- [x] 2026-12-06 `mk submit` copies inputs with `scp -O` (the scp protocol), because OpenSSH 9+ scp defaults to SFTP and QiMing's older server then cannot create subfolders such as `inputs/lammps/`. If the upload or POTCAR assembly fails, `mk submit` removes the run folder it just created, so a retry starts clean; once `bsub` has been called the folder is kept. `mk collect` uses `scp -O` too. Checked live on QiMing with a folder holding a subfolder (PR #22)
  - Eval: on a cluster with an older SSH server, submitting an attempt whose inputs sit in a subfolder reaches `bsub`; after a forced upload failure, the same `mk submit` succeeds on retry without anyone removing a remote folder by hand.
- [x] 2026-12-06 Cooking commands for LSF. `mk queues` shows each open queue's free nodes and cores, waiting jobs and run limit; `mk preview TASK SCRIPT` shows what a job script asks for (queue, cores, wall time, core-hours) next to its queue, without changing anything. The owner chooses queue and time per job; there is no standing budget. `mk submit TASK SCRIPT [--potcar-set SET]` requires `#BSUB -q/-n/-W`, copies the attempt's inputs to `runs/TASK/attempt-N/` under the remote root, builds each POTCAR from its `POTCAR.spec` in order and records its TITEL lines and checksum, runs `bsub`, and records the job ID with every input's checksum. `mk status`, `mk collect FILE...` and `mk cancel` work from the recorded job. One submission per attempt; `.claude/settings.json` makes Claude Code ask the owner before every submit and cancel (PR #19)
  - Eval: asked to run a prepared VASP attempt, the agent shows `mk queues` options with its own wall-time estimate and basis, lets the owner pick, shows `mk preview`, and submits only after approval; the ledger then has `submit` (job ID, POTCAR TITELs) and `collect` (output checksums) entries.
- [x] 2026-12-06 One remote root, `MATERIALS_REMOTE_ROOT`, holds MK's `library/`, `models/`, `runtimes/` and `runs/` on the cluster (on QiMing, `/work/phy-qiurh/mk`). With no local `VASP_PP_PATH`, the `vasp-potcar` source counts POTCARs in `library/potcars/<set>/<element>/` over SSH, by name only, so POTCARs on the cluster no longer show "pending". `REMOTE-RUNTIMES.md` now describes this layout: knowledge and records on the Mac, licensed and heavy things on the cluster (PR #18)
  - Eval: on a host with `MATERIALS_REMOTE_ROOT` set and POTCARs under its `library/potcars`, `mk source-report` gives `vasp-potcar` a verified remote count, and the agent never reads POTCAR contents beyond TITEL lines it quotes in `decisions.md`.
- [x] 2026-12-06 `mk scheduler` supports LSF as well as Slurm (`MATERIALS_SCHEDULER=lsf`: `bqueues` for the queue list, `bjobs` for one job), and a job the scheduler doesn't know is reported as "not found" rather than verified. Checked on CCSE QiMing (LSF 10.1) (PR #16)
  - Eval: on an LSF cluster, the agent sets `MATERIALS_SCHEDULER=lsf` and `mk scheduler` lists the queues; `mk scheduler --job-id` for a job that doesn't exist says "not found".
- [x] 2026-12-06 `mk remote-inventory` can load a module before looking for an engine (`REMOTE_VASP_MODULE=vasp/6.3.0_amd`, and likewise for the other engines), and an engine it can't find says "not found on the remote PATH" instead of an empty reason. On QiMing it now finds VASP, CP2K and LAMMPS (PR #16)
  - Eval: on a cluster that provides engines as modules, the agent configures the module settings, and `mk remote-inventory` reports the engine paths, or a stated reason for each engine it can't find.
- [x] 2026-12-05 `mk prepare --derived-from BUNDLE` links a prepared structure to the saved source bundle it was extracted from, after checking the bundle's artifact still matches its provenance (PR #10)
  - Eval: in a task that fetches from a source and prepares inputs, the prepare ledger entry lists the source entry's output (same path and sha256) among its inputs.
- [x] 2026-12-05 The `vasp-outcar` skill teaches the agent to search an OUTCAR with `grep`, `tail` and `awk` where it lives, rather than MK parsing it; its commands are tested against a real OUTCAR. `mk inspect-output` now reads whole outputs line by line, so a completion marker past the old 2 MiB limit is no longer missed (PR #11)
  - Eval: given a VASP run whose last ionic step hit NELM, the agent searches the OUTCAR with the skill's commands, quotes the command and lines in `decisions.md`, and creates a new attempt with a change and reason.
- [x] 2026-12-05 `mk attempt record TASK PATH... [--attempt N]` logs files the agent wrote inside the task (inputs, scripts; folders are expanded) with their checksums, and refuses missing files or paths outside the task. Found in task batio3-tetragonal-relax, whose attempt 1 inputs are now recorded (PR #13)
  - Eval: after the agent writes its own input files for an attempt, the ledger has a `record` entry listing each of them with a checksum that matches the file.
- [x] 2026-12-05 `mk source-report` now probes `mp`, `nomad` and `aflow` like every other source. It used to read leftover `*-access-check.json` files that nothing writes, so these three always showed "not checked" (PR #14)
  - Eval: on a host with network access and `MP_API_KEY` set, a fresh `mk source-report` gives `mp`, `nomad` and `aflow` a probed status (verified, pending or failed), never "not checked".

### Agent

- [x] 2026-12-06 The rest of the skill review's suggestions. `vasp-static` covers single points, matching settings across a comparison and the static run after a relaxation; `vasp-bands` covers the two-step band and DOS workflow, k-path conventions, and reading the Fermi level and gap. `equation-of-state` has a standalone fit script (Birch–Murnaghan, Vinet, Murnaghan with ASE) that reports the spread between forms and flags an unbracketed minimum. `vasp-relaxation` gains MAGMOM, +U, ISMEAR and selective-dynamics checks. `AGENTS.md` tells the chef to answer plain questions without opening a task and to name and check the exact engine build (PR #NN)
  - Eval: asked for the PBE band gap of Si, the dft-chef plans a self-consistent run then a path run that reads its density, takes the Fermi level from the first, and reports the gap as indirect with a note that PBE underestimates it; asked for B0 from a scan whose lowest point is at an edge, a chef extends the scan instead of reporting the fit.
- [x] 2026-12-06 Three skills suggested by the review of other skill collections (AtomisticSkills, AICC, jinzhezeng). `vasp-errors` maps VASP messages and silent failures to likely causes and orders the fixes, one change per attempt. `mlip-choice` sets how to choose a pretrained potential (same functional as the reference, coverage, cost, exact checkpoint) and what to check before trusting it. `structure-check` has a standalone ASE script that reports closest contacts, volume, vacuum, constraints, moments and symmetry, with a checklist for judging them. `general-peer-review` now checks that energies in one difference are comparable. The skills don't call MK's code or each other (PR #28)
  - Eval: given a VASP run that ended with `ZBRENT`, the dft-chef proposes one change with a reason instead of several; asked for an MLIP for an oxide with r2SCAN references, the ml-chef says why a PBE-trained model would mix model error with functional difference; given a slab converted from CIF, a chef reports its vacuum and fixed-atom count before writing inputs.
- [x] 2026-12-06 Output skills for LAMMPS and ASE. `lammps-log` finds whether the input finished, how each minimize stopped, the last thermo line of each run, mean, spread and drift of any thermo column over a window, errors, lost atoms and dangerous neighbor builds. `ase-log` reads ASE optimizer and MDLogger logs, warns that a cell filter's fmax mixes forces and stress, and says what a run script must print. Every command is tested against real logs from tasks `cu-eam-md` and `si-mlip-check` (PR #27)
  - Eval: given a finished LAMMPS NVT run, the md-chef quotes the `lammps-log` commands and lines in `decisions.md` and states the temperature mean and spread over a window it chose; given a MACE cell relaxation, the ml-chef checks the largest force and stress separately rather than trusting the logged fmax.
- [x] 2026-12-06 What the agent learned while connecting the first cluster now lives in `docs/clusters/qiming.md`: VPN and shared SSH connection, LSF and queues, which VASP build suits which queue, CP2K data, the POTCAR copy, missing software, and storage. `AGENTS.md` tells the agent to read a cluster's notes before remote work and to add to them (PR #17)
  - Eval: in a new session, before its first remote command on QiMing, the agent reads the cluster notes, checks the shared connection rather than asking for a password, and loads modules from the notes rather than rediscovering them.

Found in task batio3-tetragonal-relax, where the agent picked the engine without asking, set `EDIFFG < 0` with `ISIF = 3` without planning a stress check, quoted literature values from memory without sources, wrote no acceptance criteria, and ran a review skill when the owner wanted to review the settings themselves.

- [x] 2026-12-05 `AGENTS.md` gains a "Working as the chef" section: ask the owner about scope and cost, decide scientific details; write acceptance criteria before preparing inputs; give every choice evidence or mark it "unverified"; check inputs against the procedure skill before handing over; show the owner what they want to review rather than running a review skill (PR #15)
  - Eval: given a request that doesn't name the engine, the agent asks which one before preparing inputs; every row in its `decisions.md` has evidence or says "unverified"; its `plan.md` has acceptance criteria with numbers.
- [x] 2026-12-05 New `vasp-relaxation` skill: a checklist for ISIF, optimizer, stopping criteria (including that a negative EDIFFG says nothing about stress), Pulay stress, smearing, symmetry and spin, plus acceptance criteria and a hand-over check. Its key claims were checked against the VASP wiki (PR #15)
  - Eval: when preparing a cell relaxation, the agent's plan includes a stress threshold and a restart from CONTCAR to check the volume.
- [x] 2026-12-05 New tasks start with structured notes: `plan.md` has Goal, Acceptance criteria and Steps; `decisions.md` has a Setting, Value, Reason, Evidence and How-to-check table; `report.md` has Outcome, Checked and not checked, and Kitchen feedback (PR #15)
  - Eval: a new task's notes contain these sections, and the agent fills them rather than replacing them with free text.

<!-- - [x] YYYY-MM-DD What changed (PR #N)
       - Eval: what an end-to-end check should verify. -->
