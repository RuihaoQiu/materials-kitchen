# Install and configure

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

## Settings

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
| `MATERIALS_COMPUTE_SSH` | SSH config alias or `user@host` of the cluster |
| `MATERIALS_REMOTE_ROOT` | Absolute folder on the cluster for MK's `library/` (POTCARs in `library/potcars/<set>/<element>/POTCAR`), `models/`, `runtimes/` and `runs/`. With no `VASP_PP_PATH`, POTCARs are counted there over SSH |
| `VASP_EXECUTABLE`, `CP2K_EXECUTABLE`, `LAMMPS_EXECUTABLE`, `GPUMD_EXECUTABLE` | Engine command names for this host's inventory |
| `REMOTE_VASP_EXECUTABLE` (and `REMOTE_` for each engine above) | Engine command names on the cluster |
| `REMOTE_VASP_MODULE` (and `REMOTE_CP2K_MODULE`, ...) | Module to load before looking for that engine on the cluster, e.g. `vasp/6.3.0_amd` |
| `REMOTE_TOOL_<NAME>` | Absolute path of a helper tool on the cluster that a chef may start with `mk tool-run TASK <name>`, e.g. `REMOTE_TOOL_VASPKIT`. A tool with no setting is refused |
| `MATERIALS_SCHEDULER` | `slurm` (default) or `lsf`; `submit`, `cancel`, `queues` and `preview` need it set |

Keep credentials out of URLs, command arguments, reports and commits.

## Remote engines

Model weights and scientific execution stay on remote servers; see [remote runtime organization](REMOTE-RUNTIMES.md). The [cluster guide](clusters/GUIDE.md) says how MK uses a cluster; its access, queues, builds, runtimes and models go in the ignored local note next to the guide, which the `kitchen-setup` skill writes.

| Component | What MK does | What the chef supplies |
| --- | --- | --- |
| VASP | Structure/input scaffold, POTCAR assembly from `POTCAR.spec` on the cluster, output-marker inspection | INCAR, KPOINTS, the POTCAR set, the job script |
| CP2K | Coordinate/input scaffold, output-marker inspection | Basis and potential choice, input, job script |
| LAMMPS | Data/input scaffold, output-marker inspection | Potential, units, atom style, input, job script |
| GPUMD | Structure/input scaffold, thermo-row inspection | A GPU build, NEP model and species order |
| ML | Model repository metadata and selection plans | Runtime and checkpoint on the cluster, the script that runs them |
| LSF over SSH | `queues`, `preview`, `submit`, `status`, `collect`, `cancel`; read-only `remote-inventory` and `scheduler` | The queue and time, chosen by the owner for each job |
| Slurm over SSH | `queues`, `preview`, `submit`, `status`, `collect`, `cancel`; read-only `remote-inventory` and `scheduler`. Job state and use come from `sacct`, so the cluster needs Slurm accounting | The partition and time, chosen by the owner for each job. |

SSH runs in batch mode with strict host-key verification. `mk submit` and `mk cancel` run within the compute allowance the owner sets in chat; a job outside it needs the owner's approval.
