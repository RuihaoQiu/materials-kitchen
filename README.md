# Materials Kitchen

Materials Kitchen (MK) connects a coding agent to materials databases, research archives, model repositories and preparation tools. It keeps retrieved data and its provenance together, and prepares (but does not run) inputs for simulation engines on remote compute servers.

The agent is the chef and MK the kitchen: the agent makes every scientific choice, while MK fetches, prepares, records and enforces the house rules. See [concepts](docs/CONCEPTS.md).

**Scope.** Source access, structure and input preparation, output inspection and read-only infrastructure checks. MK does not run DFT, MD, relaxations, training or model inference. VASP, CP2K, LAMMPS, GPUMD and ML runtimes belong on separately configured remote servers.

## Install

MK runs on macOS, Linux and Windows with Python 3.12 or newer. Install [uv](https://docs.astral.sh/uv/), then from the repository root:

```sh
uv sync --locked --all-extras   # shared environment in .venv, pinned by uv.lock
uv run mk check                 # fixture-only infrastructure checks
```

`--locked` installs exactly the versions and hashes in `uv.lock` and refuses to proceed if the lock is stale. Use this shared environment for normal work rather than per-task installs. Re-run it when the lock changes or on a new host; a managed cloud environment must run it in its setup step.

The `full` extra (ASE, pymatgen, spglib, pandas, PyArrow, h5py, Matplotlib, scikit-learn) is needed for structure preparation and `mk check`. A host that only needs the HTTP connectors can skip it:

```sh
uv sync --locked --no-dev       # requests only; catalog, sources, model browsing
```

`python kitchen.py ...` remains as a deprecated alias for `mk ...`.

## Configure

Every setting is read from the process environment first, then from `.env` in the repository root. `.env` is ignored by Git and is never exported to child processes. Values may be quoted and may carry a trailing `# comment`; there is no variable interpolation. Start from the template:

```sh
cp .env.example .env
```

| Setting | Purpose |
| --- | --- |
| `MP_API_KEY` | Materials Project API key |
| `ICSD_API_URL`, `ICSD_API_TOKEN` | Licensed ICSD HTTPS endpoint and bearer token |
| `GROUP_CALCULATIONS_DIR`, `LOCAL_REFERENCE_DIR` | Approved readable folders of group calculations and references |
| `VASP_PP_PATH`, `CP2K_DATA_DIR` | Authorized POTCAR and CP2K data folders (POTCARs are presence-checked only) |
| `MATERIALS_UPLOAD_DIR` | Upload folder; defaults to `uploads/` under the storage root |
| `MATERIALS_STORAGE_ROOT` | Artifact storage root; defaults to `.kitchen/` in the repository |
| `MATERIALS_COMPUTE_SSH` | SSH config alias or `user@host` for read-only remote checks |
| `MATERIALS_REMOTE_ROOT` | Absolute folder on the remote host for MK's `library/` (POTCARs in `library/potcars/<set>/<element>/POTCAR`), `models/`, `runtimes/` and `runs/`. With no `VASP_PP_PATH`, POTCARs are counted there over SSH |
| `VASP_EXECUTABLE`, `CP2K_EXECUTABLE`, `LAMMPS_EXECUTABLE`, `GPUMD_EXECUTABLE` | Engine command names for this host's inventory |
| `REMOTE_VASP_EXECUTABLE` (and `REMOTE_` for each engine above) | Engine command names on the remote host |
| `REMOTE_VASP_MODULE` (and `REMOTE_CP2K_MODULE`, ...) | Module to load before looking for that engine on the remote host, e.g. `vasp/6.3.0_amd` |
| `MATERIALS_SCHEDULER` | `slurm` (default) or `lsf` |

Keep credentials out of URLs, command arguments, reports and commits.

## Work as a task

A task is the recipe: its goal, the chef's notes, numbered attempts and an append-only ledger of every action run with `--task`.

```sh
uv run mk task new sio2-polymorphs --goal "Compare SiO2 polymorph energies"
uv run mk source mp --param formula=SiO2 --param _limit=5 --save --task sio2-polymorphs
uv run mk prepare vasp structure.cif --derived-from BUNDLE --task sio2-polymorphs  # into attempts/1/inputs/vasp
uv run mk attempt record sio2-polymorphs .kitchen/tasks/sio2-polymorphs/attempts/1/inputs  # files you wrote
uv run mk attempt new sio2-polymorphs --change "ENCUT 520" --reason "forces not converged"
uv run mk task show sio2-polymorphs
```

Each ledger line records the action, its attempt, safe arguments and the SHA-256 of every input and output file. `--derived-from` names the saved source bundle a structure file was extracted from, so the ledger links the prepared input back to its source record; MK refuses a bundle whose artifact no longer matches its provenance. Secrets in query strings and secret-looking parameters are never written. See [concepts](docs/CONCEPTS.md#the-recipe-tasks-attempts-and-the-ledger).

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
```

These fetch repository metadata only from the official MACE, CHGNet, SevenNet and GPUMD/NEP repositories. A saved plan records an exact selection; it never downloads weights or runs a model. See [model repositories](docs/MODEL-REPOSITORIES.md).

## Prepare inputs and inspect outputs

```sh
uv run mk prepare vasp structure.extxyz prepared/vasp-run   # structure + draft template
uv run mk inspect-output vasp OUTCAR
uv run mk inspect-nep nep.txt
uv run mk fetch-pinned                                      # pinned CP2K basis/potentials, NEP listing
```

Scaffolds need scientific settings and compatible libraries before use. `inspect-output` reads the whole output, however large, and reports whether the engine's completion marker appears; a completion marker does not establish convergence or valid results. To read the facts in a VASP OUTCAR, the agent searches it with `grep` using the `vasp-outcar` skill.

## Remote engines

Model weights and scientific execution are remote-only; see [remote runtime organization](docs/REMOTE-RUNTIMES.md). The first cluster, CCSE QiMing (LSF), is connected for read-only checks; see [cluster notes](docs/clusters/qiming.md). MK can't submit jobs yet.

| Component | Adapter available now | Needed before research use |
| --- | --- | --- |
| VASP | Structure/input scaffold, output-marker inspection | Licensed executable, authorized POTCARs, compute access |
| CP2K | Coordinate/input scaffold, output-marker inspection | Executable, basis/potential selection, compute access |
| LAMMPS | Data/input scaffold, output-marker inspection | Executable with required packages, potential, units, atom style |
| GPUMD | Structure/input scaffold, thermo-row inspection | GPU/CUDA executable, compatible NEP model and species order |
| ML | NEP header reader; PyTorch runtime description | Selected model, isolated runtime, approved compute |
| Slurm or LSF / SSH | Read-only `remote-inventory` (with modules) and `scheduler` queries; LSF `submit`, `status`, `collect`, `cancel` | Approved SSH route, trusted host key, real scheduler |

SSH checks use batch mode and strict host-key verification. Job submission, cancellation and budget enforcement are deferred until server access and job policy exist.

## Commands

| Command | Purpose |
| --- | --- |
| `mk catalog` | Sources, engine backends and model repositories with their settings |
| `mk source ID [--param K=V] [--url URL] [--file NAME] [--save]` | Probe or query a source, or read a file from a configured folder |
| `mk source-report` | Probe all public sources and write a connection report |
| `mk models repos` / `browse REPO` / `plan REPO ... [--save]` | Model repository metadata and selection plans |
| `mk init` | Create the storage layout |
| `mk task new ID [--goal TEXT]` / `task show ID` | Create a task with attempt 1 / summarize its attempts |
| `mk attempt new TASK --change TEXT --reason TEXT [--from N]` | Recook: a new attempt derived from an earlier one |
| `mk attempt record TASK PATH... [--attempt N]` | Log files you wrote inside the task (INCAR, KPOINTS, scripts) with their checksums |
| `mk fetch-pinned` | Cache pinned, checksum-verified public input files |
| `mk check [--online]` | Fixture-only local checks; `--online` also probes every source |
| `mk inventory` / `remote-inventory` | Engine visibility on this host / the remote host |
| `mk scheduler [--job-id ID]` | Read-only Slurm partition or LSF queue list, or one job's status |
| `mk queues` | Free nodes and cores, waiting jobs and run limit of every LSF queue open to the account |
| `mk preview TASK SCRIPT` | What a job script asks for (queue, cores, wall time, core-hours) next to its queue's free capacity, with warnings; changes nothing |
| `mk submit TASK SCRIPT [--potcar-set SET]` | Read the job script's `#BSUB -q/-n/-W` (all three required), copy the attempt's inputs to `runs/TASK/attempt-N/`, build POTCARs there from `POTCAR.spec`, run `bsub`, and record the job ID. LSF only; needs the owner's approval |
| `mk status TASK` / `mk cancel TASK` | Scheduler state of the attempt's job / kill it (cancel needs the owner's approval) |
| `mk collect TASK FILE...` | Copy named files from the run folder into the attempt's `outputs/`, with checksums |
| `mk prepare ENGINE INPUT (NEW_DIR \| --task ID) [--derived-from BUNDLE]` | Write a structure and draft input scaffold |
| `mk inspect-output ENGINE FILE` / `inspect-nep FILE` | Inspect output markers / a NEP model header |

`source --save`, `prepare` and `inspect-*` accept `--task ID [--attempt N]` to record the action in that task's ledger. Commands print JSON. A `pending` or `failed` status exits with code 1; invalid options or missing configuration exit with code 2.

## Storage and provenance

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

## Development

```sh
uv run pytest            # offline: network access is blocked in tests
uv run ruff check .
uv run ruff format .
```

CI runs lint and the test suite in one Linux job with Python 3.12. MK still targets macOS and Windows: run `uv run pytest` there before changes to paths, processes or SSH. See [testing](TESTING.md) for coverage and limits.

Known gaps and finished fixes are tracked in [IMPROVEMENTS.md](IMPROVEMENTS.md); the rules for changing the kitchen are in [AGENTS.md](AGENTS.md#improving-the-kitchen).

## Agent guidance and skills

[AGENTS.md](AGENTS.md) holds the working rules for coding agents: source-first retrieval, provenance, the preparation-only stopping point and the remote-only model policy. Codex reads it directly; Claude Code reads it through [CLAUDE.md](CLAUDE.md). Open the repository folder itself as the agent's project so the instructions load.

Four chefs share the kitchen, each started in its own session with `claude --agent NAME`: `dft-chef`, `md-chef`, `ml-chef` and `taster` (briefs in [`.agents/agents/`](.agents/agents/); see [the brigade](docs/CONCEPTS.md#the-brigade)).

Four local skills need no MCP server or engine. Codex finds them in `.agents/skills/`, Claude Code through the `.claude/skills` link:

- [`general-property-units`](.agents/skills/general-property-units/SKILL.md) checks and converts energy, force, stress and pressure units.
- [`general-peer-review`](.agents/skills/general-peer-review/SKILL.md) reviews a research plan, simulation protocol or results report.
- [`vasp-outcar`](.agents/skills/vasp-outcar/SKILL.md) finds the facts in a VASP OUTCAR with `grep`, `tail` and `awk`, on the server where it lives. Its commands are tested against a real OUTCAR.
- [`vasp-relaxation`](.agents/skills/vasp-relaxation/SKILL.md) is a checklist for preparing and accepting a VASP relaxation: what to relax, stopping criteria, Pulay stress, smearing, symmetry and spin, and the acceptance criteria to write first.
