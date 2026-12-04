# Shared Python environment readiness

Verified on **2026-12-04**, on the local Windows checkout in Documents. This report applies to that host; Cloud and remote compute environments require their own setup and checks.

## Finding and correction

The preparation/analysis libraries were declared in `pyproject.toml` and `uv.lock`, but only `.kitchen/api-env` had been installed locally. The full `.venv` was absent. A test task therefore installed an ASE/spglib subset in its own ignored task directory.

The full locked project environment is now installed in `.venv`. Normal tasks use this shared environment. The optional API-only environment remains available for HTTP-only clients. Existing task environments and task artifacts were preserved.

## Verified equipment

- Python 3.12.16; pinned setup tool uv 0.13.12 in `.kitchen/tools-env`.
- 44 installed project packages, synchronized from the unchanged `uv.lock`.
- Successful imports: ASE 3.30.0, pymatgen 2026.10.24, spglib 2.8.0, NumPy 2.5.5, pandas 3.1.2, PyArrow 24.0.0, Matplotlib 3.11.2, h5py 3.16.0, scikit-learn 1.9.1, requests 2.34.2.
- `kitchen.py check`: artifact checksum/provenance, ASE/pymatgen/CIF round-trips, four engine input/output fixtures, Parquet round-trip, NEP text header, task layout and mock scheduler budget all passed. Fixtures establish file-adapter readiness, not live engine access or convergence.
- Repeat setup reused all 44 packages. `uv pip check` found no incompatible installed dependencies.
- Offline connector/model regression tests passed; setup failure checks verify that an unsupported Python stops early and a failed locked sync is reported as incomplete without changing dependency locks.

## Reproduce

From the repository root, using a working Python 3.12 interpreter:

```powershell
python setup_environment.py --check
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

On Linux, use `bash setup.sh` with Python 3.12 selected, then `.venv/bin/python -B -m unittest discover -s tests -v`. The Windows installation was exercised here; the Linux entry point delegates to the same cross-platform setup script and has not been executed on a Linux host during this change.

Setup tooling is pinned with official PyPI wheel hashes in `requirements-tools.lock`; scientific-library versions and hashes remain in `uv.lock`. Detailed machine records are ignored files at `.kitchen/provenance/python-environment.json`, `python-installed.txt`, and `python-infrastructure-check.json`.

## Pending access

VASP, CP2K, LAMMPS, GPUMD, approved SSH/Slurm access, and licensed POTCAR files remain pending. This installation does not provide model weights or ML execution runtimes. All model storage/execution remains remote-only. Source connections were not re-probed for this dependency change.

No DFT, MD, relaxation, training, or scientific inference was run.
