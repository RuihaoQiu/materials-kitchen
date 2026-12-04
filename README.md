# materials-kitchen

Codex Cloud is the agent-side workspace for materials sources, structure and data preparation, and output inspection. Use a separately configured compute host for licensed or GPU-heavy engines. See [the readiness report](READINESS.md) for what worked on this Cloud instance.

## Set up and check

From the existing checkout at `/workspace/materials-kitchen`, use Python 3.12 and `uv`.

```sh
bash setup.sh
.venv/bin/python kitchen.py stock
.venv/bin/python kitchen.py check
.venv/bin/python kitchen.py check --online
```

`uv.lock` pins dependencies and records artifact hashes. The optional `stock` command installs a small, checksum-verified CP2K data subset and a NEP catalog README from pinned upstream revisions. It prints the cached paths. Keep the NEP README and model artifact distinct. Neither check invokes an engine, trains a model, or performs inference. The aggregate command exits nonzero on a local check failure and reports external access issues per component in its JSON output.

## Find and retrieve ingredients

`kitchen.py catalog` lists supported sources, examples, access requirements, and equipment. `source ID` runs a small probe or lists a sample of a configured local folder. Use `--param KEY=VALUE` for API query parameters and pagination, or `--url HTTPS_URL` for a known artifact on a permitted source origin. Add `--save` to retain the bytes and provenance. Source-specific APIs expose different queries and page parameters. The bounded client accepts up to 2 MiB per response, checks HTTPS, and reports redirect responses so a reviewed destination can be selected explicitly. Use an appropriately configured client and persistent storage for large archives.

```sh
.venv/bin/python kitchen.py source mp --param material_ids=mp-149 --save
.venv/bin/python kitchen.py source uploads --file example.cif --save
.venv/bin/python kitchen.py source mptrj --url https://api.figshare.com/v2/articles/23713842 --save
```

Enter `MP_API_KEY` in Cloud environment secrets for `api.materialsproject.org`. For ICSD, use the licensed endpoint and authentication method issued by the provider. The prepared adapter supports a bounded HTTPS JSON endpoint configured through `ICSD_API_URL` with a bearer secret named `ICSD_API_TOKEN`. Confirm the licensed URL and auth scheme before adding a host-scoped secret in settings. Never place credentials in URLs, command-line parameters, repository files, or provenance. Resolve provider redirects and any additional hosts through the restricted Cloud network policy.

For local data, configure `GROUP_CALCULATIONS_DIR`, `LOCAL_REFERENCE_DIR`, and optionally `MATERIALS_UPLOAD_DIR`. Shared downloads are the fallback upload location. VASP pseudopotential inspection uses `VASP_PP_PATH` and checks presence. Inspect the CP2K installation's own data and its selected basis and potential entries before running future jobs. Use the pinned public files as reference artifacts.

## Storage and provenance

Set `MATERIALS_STORAGE_ROOT` to a mounted writable artifact directory when persistence or sharing is needed. The default is the ignored `.kitchen/` directory in this checkout. External artifact storage and Cloud snapshot restoration require separate verification.

| Directory | Contents |
| --- | --- |
| `raw/` | Original samples and source, revision or identifier, retrieval time and checksum. Preserve the original bytes. |
| `prepared/` | Converted structures, engine templates, and transformation metadata. Record units, settings, and the source hash. |
| `models/` | Approved model artifacts or manifests. Record format, revision, checksum, supported elements, units, training domain and license. |
| `results/` | Outputs and analysis artifacts, including input hashes and job IDs. |
| `tasks/` | One folder per task with a goal, constraints, budget, plan, decisions, inputs, outputs and report. |
| `cache/`, `provenance/` | Disposable tooling cache and space for additional provenance records. |

`kitchen.py task TASK_ID` creates a new task record. Preserve source IDs, units and transformations, model and settings versions, scheduler IDs, elapsed time, measured resource use, and reasons for failed jobs.

## Preparation, analysis, and compute

ASE and pymatgen cover structure I/O and conversion. Use spglib for symmetry and a documented species/occupancy and tolerance policy for deduplication. pandas, PyArrow and h5py cover tabular and container formats. Matplotlib provides plotting, and scikit-learn is installed for future CPU ML work. This setup checks imports, parser fixtures and a Parquet round-trip.

- `kitchen.py prepare ENGINE INPUT NEW_DIRECTORY` writes a structure and scaffold for VASP, CP2K, LAMMPS, or GPUMD. Review units, periodicity, species ordering and the chosen basis or potential before completing each template. LAMMPS data uses ASE's default atomic style and metal units. CP2K's XYZ coordinates carry no cell, so use the accompanying provenance record.
- `kitchen.py inspect-output ENGINE FILE` inspects a bounded prefix for process markers or counts GPUMD numeric rows. Use ASE or pymatgen's engine parsers and independently check convergence and scientific applicability during research.
- `kitchen.py inspect-nep FILE` reads an NEP header and reports its declared species. Store the model revision, checksum and supported domain separately. PyTorch is described as a separate runtime so the compute owner can select the build compatible with the model and CUDA. Loading or deserializing models is outside readiness.
- `kitchen.py inventory` checks executable visibility using PATH or `VASP_EXECUTABLE`, `CP2K_EXECUTABLE`, `LAMMPS_EXECUTABLE`, and `GPUMD_EXECUTABLE`. Verify versions, build features, and libraries on the actual compute host before use.
- `kitchen.py scheduler` uses local Slurm or batch-mode SSH with strict host-key checking when `MATERIALS_COMPUTE_SSH` is configured. `--job-id` reads status for an existing Slurm job. Set up approved SSH access and known hosts through the compute provider. The mock scheduler tests budget reservations and cancellation. Live submission, cancellation, log collection and budget enforcement are deferred until compute access and job policy are defined.
- `kitchen.py remote-inventory` runs a read-only command-path check over the same SSH route. Override remote names with `REMOTE_VASP_EXECUTABLE`, `REMOTE_CP2K_EXECUTABLE`, `REMOTE_LAMMPS_EXECUTABLE`, and `REMOTE_GPUMD_EXECUTABLE` when the installation uses custom paths.

Record scientific assumptions and applicability when developing research workflows. Use the [AtomisticSkills reference](https://github.com/learningmatter-mit/AtomisticSkills) to evaluate optional tools case by case.

## Local Materials Project credentials (Windows)

Copy `.env.example` to `.env` beside `suppliers.py`, then fill `MP_API_KEY` locally.
Environment variables take precedence over the local file. The MP adapter reads the file on each call; no app
restart is needed. `.env` and `.env.*` are ignored by Git, except `.env.example`.
Do not put credentials in commands, URLs, reports or commits. A value can be
unquoted or single/double quoted; shell expansion and variable interpolation are
not supported.

For the local API-only environment prepared in this checkout, run from the repo:

```powershell
.\.kitchen\api-env\Scripts\python.exe -B kitchen.py source mp
```

This checks one existing record (`mp-149`); it does not run scientific calculations.
The API-only environment is not the full scientific preparation environment.
To create the API-only environment from a fresh clone, run `python setup_api.py`
with Python 3.12. It reads package versions and hashes from `uv.lock`. The generated
environment and dependency records stay under the ignored `.kitchen/` directory.

Run offline checks with `.\.kitchen\api-env\Scripts\python.exe -B -m unittest discover -s tests -v`.
Run bounded source checks with `.\.kitchen\api-env\Scripts\python.exe -B check_sources.py`.
See [local source readiness](LOCAL-SOURCE-READINESS.md) for the dated results and limits.
