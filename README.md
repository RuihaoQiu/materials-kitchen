# Materials Kitchen

Materials Kitchen (MK) connects a coding agent to materials databases, research archives, model repositories, and preparation tools. It keeps retrieved data and its provenance together and provides adapters for future work on remote compute servers.

The implementation is a Python package with an `mk` command-line entry point (`uv run mk ...`).

**Current scope:** source access, structure/data preparation, fixture inspection, and infrastructure checks. Setup does not run DFT, MD, relaxation, model training, or scientific inference. VASP, CP2K, LAMMPS, GPUMD, and heavy ML runtimes are intended to run on separately configured remote servers; those connections are pending.

## Current readiness

The shared local preparation/analysis environment was installed and verified on **2026-12-04**; see [shared Python readiness](LOCAL-ENVIRONMENT-READINESS.md). The source checks below retain their original dates.

Readiness is specific to the machine and the operation tested. A working metadata query does not establish that a dataset can be fully downloaded or a model can be used by an engine.

The following results were recorded on the local Windows checkout on **2026-12-03**:

| Source | Verified operation | Remaining limits |
| --- | --- | --- |
| Materials Project | Authenticated metadata queries and bounded structure retrieval | Retain returned source IDs; no scientific validation |
| NOMAD | Public metadata retrieval and cursor pagination | Raw files and processed archive downloads untested |
| AFLOW | Metadata retrieval, pagination, exact AUID lookup | Calculation-file downloads untested |
| AFLOW prototypes | Encyclopedia index retrieval | Individual prototype retrieval untested |
| Materials Cloud | Archive record metadata | Dataset-file downloads untested |
| MPtrj | Figshare release metadata and file manifest | Full dataset not downloaded |
| Published datasets | DataCite DOI metadata for one reference dataset | Other publishers and file hosts untested |
| OpenKIM | One-model metadata query | Model artifacts and runtime compatibility untested |
| NIST potentials | Repository index retrieval | Individual potential files untested |
| Published NEP models | Pinned upstream model-listing README | Model weights, associated datasets, and runtime compatibility untested |
| CP2K input libraries | Pinned basis and pseudopotential files, with checksum verification | Remote installation and its selected libraries unconnected |
| COD | Connection attempted | HTTPS requests timed out; retrieval unverified |
| ICSD | Adapter prepared | Licensed endpoint and provider authentication required |
| Local uploads | Folder access and a temporary file fixture | Actual user datasets not supplied |
| Group calculations, local references, VASP POTCARs | Folder adapters prepared | Approved paths and applicable licenses required |

See [local source readiness](LOCAL-SOURCE-READINESS.md) for details. [Cloud readiness](READINESS.md) is an earlier report from a different machine; local successes do not update that Cloud environment automatically.

## Quick start

Install [uv](https://docs.astral.sh/uv/), then from the repository root (any OS):

```sh
uv sync --locked --all-extras   # full preparation/analysis environment in .venv
uv run mk check                 # fixture-only infrastructure checks
uv run mk catalog
```

`uv sync` installs exactly the versions and hashes pinned in `uv.lock` into the shared `.venv`; `--locked` refuses to proceed if the lock is out of date. Use this shared environment for normal source, preparation, and analysis tasks. Re-run it when provisioning another host or when the lock changes. It does not run scientific calculations or provision remote servers.

For a host that only needs HTTP connectors, omit the scientific extra:

```sh
uv sync --locked --no-dev
uv run mk catalog
```

The API-only install contains `requests` and its dependencies; structure preparation and `mk check` need the `full` extra.

`python kitchen.py ...` still works as a deprecated alias for `mk ...`.

### Configure the Materials Project key

Create a local credential file without replacing an existing one:

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
notepad .env
```

Fill the value locally and save:

```dotenv
MP_API_KEY=
```

The MP adapter checks `MP_API_KEY` in the process environment first, then reads `.env` in the repository root. No restart is needed for local file changes. Single/double quoted values and trailing comments are supported; shell expansion and variable interpolation are not.

Only the MP key has this `.env` fallback. Configure the other settings below as environment variables. `.env` and `.env.*` are ignored by Git, except the empty `.env.example` template. Keep credentials out of URLs, command arguments, reports, and commits.

For Cloud use, configure the key through the environment's secret settings and permit the intended API destination, `api.materialsproject.org`. Credentials and local files are not synchronized by cloning the repository.

Check the connection:

```powershell
uv run mk source mp
```

## Search and retrieve data

A source command without additional options runs a small readiness probe. Add API parameters for an actual query, and `--save` to retain the response and provenance.

### Example: find SiO2 structures

```powershell
$result = (uv run mk source mp --param formula=SiO2 --param deprecated=false --param _limit=10 --param _sort_fields=nsites --param _fields=material_id,formula_pretty,symmetry,nsites,structure,origins --save) | ConvertFrom-Json
$data = Get-Content -LiteralPath (Join-Path $result.bundle "artifact") -Raw | ConvertFrom-Json
$data.data | Select-Object material_id, formula_pretty, nsites, symmetry
```

This retrieves at most ten existing records, ordered by site count. It does not rank stability or establish that the records represent distinct polymorphs. The saved `structure` field contains lattice and site data; `origins` records the available source calculation references. Preserve the returned identifiers and units when preparing derivatives.

### Other bounded examples

```powershell
uv run mk source nomad --save
uv run mk source aflow --save
uv run mk source mptrj --url https://api.figshare.com/v2/articles/23713842 --save
```

APIs have different filters and pagination rules. `--param KEY=VALUE` passes source-specific parameters. `--url HTTPS_URL` selects an artifact on an allowed source origin; credentialed MP and ICSD connectors use their configured endpoints instead. The CLI reports byte counts, checksums, and saved bundle locations rather than formatting every dataset's contents.

Retrieval is limited to **2 MiB per response**, uses HTTPS and inherited proxy/CA settings, and does not automatically follow redirects. A redirect or oversized response requires a reviewed destination or a separate download workflow. Large datasets and model weights are not downloaded by the readiness checks.

## Verify the setup

The current regression baseline covers sources, models, storage/provenance, file adapters, compute checks, CLI behavior, setup, and reporting. Run it in the shared environment:

```powershell
uv run pytest
```

pytest-socket blocks network connections in the test process; external services and installers are mocked. See [testing](TESTING.md) for the coverage matrix, commands, and limits. These tests do not run scientific calculations or validate live compute access.

Check the remaining public source connections:

```powershell
uv run mk source-report
```

The checker saves raw samples and a machine-readable report at `.kitchen/provenance/source-connections.json`. It distinguishes verified metadata/index access, sample downloads, incomplete requests, and missing configuration. Existing MP, NOMAD, and AFLOW verification reports are reused when present; they are not refreshed by this command. Their absence in a fresh clone is not evidence of a working connection: run the respective `source` probes separately.

Read the per-source statuses. Completion of the checker process does not mean every source passed. COD parsing requires ASE from the full environment. Individual API errors and access dependencies remain visible in the report.

## Browse pretrained models

Connect to official **MACE, CHGNet, SevenNet and GPUMD/NEP** repositories, browse releases or checkpoint directories, and choose the exact file before any download.

```powershell
uv run mk models repos
uv run mk models browse mace --limit 3
uv run mk models browse chgnet --path 0.3.0
uv run mk models browse sevennet --limit 3
uv run mk models browse nep --limit 10
```

These operations retrieve metadata only. Exact selections can be recorded with `models plan`; plans do not download weights, deserialize models, install runtimes or run inference. Review checkpoint-specific licenses, supported species, training domain, task, output units and runtime requirements before use. Repository licenses and file sizes may not describe checkpoint licenses or Git LFS artifact sizes.

See [model repository browsing and selection](docs/MODEL-REPOSITORIES.md) for pagination, pinned revisions, selection manifests and the later download/execution boundary.

## Full preparation and analysis environment

The `full` extra (installed by `uv sync --all-extras`) includes ASE, pymatgen, spglib, pandas, PyArrow, h5py, Matplotlib, and scikit-learn. `mk check` exercises imports, structure/format round-trips, fixture inspection, storage, and a mock job budget. `mk check --online` additionally probes catalog sources. These commands do not launch scientific engines or execute models. A managed Cloud environment must run `uv sync` in its setup step; cloning the repository alone does not install packages.

`mk fetch-pinned` (alias `stock`) retrieves pinned public CP2K input files and an NEP README with checksums. A listing is distinct from a model artifact, and public library files are not evidence of a connected engine.

## Remote engines and ML backends

**Model weights and model execution are remote-only.** The local/Cloud agent keeps catalogs, metadata and selection plans. Use versioned remote checkpoint storage, separate framework runtimes and per-job output directories. See [remote runtime organization](docs/REMOTE-RUNTIMES.md) for the proposed layout and provisioning sequence. No remote model runtime is configured yet.

The remote-server connection method will be supplied separately. No engine is currently claimed to be connected.

| Component | Existing adapter | Requirements before research use |
| --- | --- | --- |
| VASP | Structure/input scaffold and output-marker inspection | Licensed executable, authorized POTCARs, settings and compute access |
| CP2K | Coordinate/input scaffold and output-marker inspection | Executable, compatible basis/potential selections, cell and compute access |
| LAMMPS | Data/input scaffold and output-marker inspection | Executable with required packages, potential, units and atom style |
| GPUMD | Structure/input scaffold and thermo-row inspection | Executable, GPU/CUDA environment, compatible NEP model and species order |
| ML | scikit-learn dependency; PyTorch runtime description; NEP header reader | Selected architecture/model, compatible isolated runtime and approved compute |
| Slurm / SSH | Read-only resource/status queries; mock budget and cancellation | Approved SSH route, identity, trusted host key and actual scheduler |

Configure these environment variables when the relevant resources are available:

| Setting | Purpose |
| --- | --- |
| `MATERIALS_COMPUTE_SSH` | SSH config alias or `user@hostname` for read-only remote checks |
| `REMOTE_VASP_EXECUTABLE`, `REMOTE_CP2K_EXECUTABLE`, `REMOTE_LAMMPS_EXECUTABLE`, `REMOTE_GPUMD_EXECUTABLE` | Remote command names or executable paths |
| `VASP_EXECUTABLE`, `CP2K_EXECUTABLE`, `LAMMPS_EXECUTABLE`, `GPUMD_EXECUTABLE` | Executable overrides for the current host's inventory |
| `VASP_PP_PATH`, `CP2K_DATA_DIR` | Authorized local/mounted input-library locations |
| `ICSD_API_URL`, `ICSD_API_TOKEN` | Provider-issued licensed HTTPS endpoint and bearer credential, after confirming that authentication contract |
| `GROUP_CALCULATIONS_DIR`, `LOCAL_REFERENCE_DIR` | Approved readable source directories |
| `MATERIALS_UPLOAD_DIR` | Explicit upload directory |
| `MATERIALS_STORAGE_ROOT` | Artifact storage root; defaults to `.kitchen/` |

SSH checks require batch-mode authentication and strict host-key verification. Live job submission, cancellation, log collection, and compute-budget enforcement are deferred until server access and job policy are defined. Mock checks do not establish a live scheduler connection. Never deserialize untrusted model files during readiness checks.

## CLI reference

Use the shared `.venv` for normal tasks. The optional API-only Python supports source access, catalog discovery, and basic inventory; preparation and aggregate checks require the full environment.

| Command | Purpose |
| --- | --- |
| `mk catalog` | List source and backend capabilities and settings |
| `mk models repos` | List model repositories and official documentation |
| `mk models browse REPO` | Browse model release/directory metadata with pagination |
| `mk models plan REPO ... [--save]` | Record an exact artifact selection without downloading or running it |
| `mk source ID` | Probe a source or inspect a configured folder |
| `mk init` | Create the artifact storage layout |
| `mk task TASK_ID` | Create a task record with plan, decisions, inputs, outputs and report |
| `mk fetch-pinned` | Cache pinned public input-library samples and NEP listing |
| `mk check [--online]` | Full local infrastructure checks, optionally with source probes |
| `mk inventory` | Inspect current-host executable/module visibility |
| `mk remote-inventory` | Read-only remote executable-path inspection |
| `mk scheduler [--job-id ID]` | Read-only Slurm resource or existing-job status query |
| `mk prepare ENGINE INPUT NEW_DIRECTORY` | Write a structure and draft input scaffold; no engine execution |
| `mk inspect-output ENGINE FILE` | Inspect output markers or numeric-row presence; no convergence guarantee |
| `mk inspect-nep FILE` | Read a text NEP header and declared species; no inference |

Input scaffolds require scientific settings and compatible libraries before use. Marker inspection alone does not establish successful convergence or valid results.

## Codex agent guidance and skills

Open this repository folder itself as the Codex project and start the task chat there. A chat started in a sibling Work Vault folder will not automatically discover this repository's instructions merely because the repository is mentioned.

Read [AGENTS.md](AGENTS.md) for the source-first workflow, task provenance, input-preparation stopping point, and remote-only model policy. For structure retrieval, use an appropriate MK connector before an open-web fallback; web searches remain available for context and official documentation. After adding or updating project guidance, start a fresh chat from the repository to verify that the instructions are loaded.

The following skills work with local files and require no MCP server or simulation engine.

- [`$general-property-units`](.agents/skills/general-property-units/SKILL.md) checks and converts energy, force, stress, and pressure units.
- [`$general-peer-review`](.agents/skills/general-peer-review/SKILL.md) reviews a local research plan, simulation protocol, or results report.

## Storage and provenance

The default artifact root, `.kitchen/`, is ignored by Git. Original response bundles contain `artifact` and `provenance.json` with the source, identifier, retrieval time, byte count, and SHA-256 checksum.

| Directory | Contents |
| --- | --- |
| `raw/` | Original retrieved files and response bundles |
| `prepared/` | Converted structures, input scaffolds and transformation records |
| `models/` | Local selection plans and metadata; checkpoint weights reside on approved remote servers |
| `results/` | Future outputs and reports |
| `tasks/` | Task-specific goals, constraints, plans, decisions and artifacts |
| `cache/` | Disposable tooling cache |
| `provenance/` | Additional connection reports and evidence |
| `uploads/` | Default Windows upload folder, created when needed |

Windows uploads default to `.kitchen/uploads` under the configured storage root; Linux retains `/workspace/shared/downloads`. Set `MATERIALS_UPLOAD_DIR` explicitly on other machines or when using a different layout. The folder must exist. For example, on Windows:

```powershell
New-Item -ItemType Directory -Force .kitchen\uploads | Out-Null
uv run mk source uploads
```

Remote storage persistence and Cloud environment restoration require separate verification. Git contains the code, dependency lock, empty credential template, tests, and dated readiness reports; it excludes real credentials, installed environments, downloaded structures, datasets, and model artifacts.