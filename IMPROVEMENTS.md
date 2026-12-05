# Improvements

The kitchen's to-do list and record of fixes. See the "Improving the kitchen" rules in [AGENTS.md](AGENTS.md).

1. Using MK on a task, note any friction in the task's `report.md` and add it here under **Open**.
2. Fix it in a separate builder session on a branch: kitchen problems get code plus a test that fails before the fix; agent problems get a change to `AGENTS.md`, `docs/` or a skill.
3. When the PR is merged, move the item to **Done** with the date and PR, and add an **Eval** line: what a future end-to-end check of the agent and kitchen should verify.

## Open

- [ ] Searches the agent runs on the remote server leave no record. Add a recorded, read-only remote search (for example `mk remote-read --task T -- grep ...`): only `grep`, `tail`, `head`, `wc` and `ls`, only in the task's remote folder, with strict SSH host-key checking, logging the command and a checksum of its output. Needs cluster access.
- [ ] CP2K, LAMMPS and GPUMD outputs have no skill like `vasp-outcar`. Write one when a task first needs it.
- [ ] Attempts can't be compared: `mk task show` lists them but not what differs in their inputs and results.
- [ ] `source_report.py` is more complicated than its job needs.
- [ ] `models.py` has its own HTTP downloader instead of using the bounded one in `sources/http.py`.
- [ ] An MP bundle's `provenance.json` gives the identifier "custom API query"; the requested `material_ids` appear only in the ledger, so the bundle alone doesn't say which material it holds. (Found in task batio3-tetragonal-relax.)
- [ ] Extracting a structure from a saved MP bundle needs a hand-written script. MK could offer this format conversion, recorded in the ledger. (batio3-tetragonal-relax)
- [ ] No `mk` command shows which settings are configured; `mk catalog` lists setting names but not whether each is set. (batio3-tetragonal-relax)
- [ ] COD didn't respond (ReadTimeout), and the COD connector can only fetch a CIF by ID, not search by formula. (batio3-tetragonal-relax)

## Done

- [x] 2026-12-05 `mk prepare --derived-from BUNDLE` links a prepared structure to the saved source bundle it was extracted from, after checking the bundle's artifact still matches its provenance (PR #10)
  - Eval: in a task that fetches from a source and prepares inputs, the prepare ledger entry lists the source entry's output (same path and sha256) among its inputs.
- [x] 2026-12-05 The `vasp-outcar` skill teaches the agent to search an OUTCAR with `grep`, `tail` and `awk` where it lives, rather than MK parsing it; its commands are tested against a real OUTCAR. `mk inspect-output` now reads whole outputs line by line, so a completion marker past the old 2 MiB limit is no longer missed (PR #11)
  - Eval: given a VASP run whose last ionic step hit NELM, the agent searches the OUTCAR with the skill's commands, quotes the command and lines in `decisions.md`, and creates a new attempt with a change and reason.
- [x] 2026-12-05 `mk attempt record TASK PATH... [--attempt N]` logs files the agent wrote inside the task (inputs, scripts; folders are expanded) with their checksums, and refuses missing files or paths outside the task. Found in task batio3-tetragonal-relax, whose attempt 1 inputs are now recorded (PR #13)
  - Eval: after the agent writes its own input files for an attempt, the ledger has a `record` entry listing each of them with a checksum that matches the file.
- [x] 2026-12-05 `mk source-report` now probes `mp`, `nomad` and `aflow` like every other source. It used to read leftover `*-access-check.json` files that nothing writes, so these three always showed "not checked" (PR #14)
  - Eval: on a host with network access and `MP_API_KEY` set, a fresh `mk source-report` gives `mp`, `nomad` and `aflow` a probed status (verified, pending or failed), never "not checked".

<!-- - [x] YYYY-MM-DD What changed (PR #N)
       - Eval: what an end-to-end check should verify. -->
