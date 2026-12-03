# Codex Cloud readiness · 2026-12-03

The preparation environment is installed in `.venv` in the existing checkout. Infrastructure verification covered small read-only requests and fixtures. Scientific validation is outside this setup.

## Local equipment

| Component | Observed state | Evidence or dependency |
| --- | --- | --- |
| Cloud and dependency lock | Installed and verified | Linux x86-64, Python 3.12.14, uv 0.13.9. Repeated locked sync succeeded. |
| Preparation and analysis | Installed and verified | ASE 3.30.0, pymatgen 2026.10.24, spglib 2.8.0, Matplotlib 3.11.2, pandas 3.1.2, PyArrow 24.0.0, h5py 3.16.0. Structure and CIF round-trips, synthetic output parsing, and Parquet round-trip passed. |
| Storage | Local layout verified | A sample and its checksum were read back. Task record creation passed. Persistent shared artifact storage is pending selection and verification. |
| VASP | Adapter fixture passed | Executable and authorized POTCAR path unavailable. Requires group license and installation or compute access. |
| CP2K | Adapter fixture passed, public data cached | Pinned `BASIS_MOLOPT` and `GTH_POTENTIALS` retrieved and checksum-verified. CP2K executable and runtime library compatibility remain pending. |
| LAMMPS | Adapter fixture passed | Executable, build packages and model selection remain pending. |
| GPUMD | Adapter fixture passed | Executable, GPU runtime and compatible model remain pending. |
| ML | Local scikit-learn 1.9.1 import passed; NEP metadata fixture passed | PyTorch is pending a model-compatible environment. No group model artifact was supplied. |
| Compute | Mock budget and cancellation passed | SSH client available. Slurm and GPU devices were not visible. Requires approved compute access, known host key, and actual scheduler and engine inventory. |

## Sources

| Source | State in this instance |
| --- | --- |
| Materials Project | Connector prepared. `MP_API_KEY` and the API domain grant are pending. |
| ICSD | Licensed connector prepared for bearer JSON. Exact licensed endpoint, authentication scheme and secret remain pending. |
| COD | Cloud proxy denied `www.crystallography.net`; CIF retrieval is unverified. |
| AFLOW and Prototype Encyclopedia | Cloud proxy denied `aflow.org`; AFLUX response and prototype access are unverified. |
| NOMAD | Cloud proxy denied `nomad-lab.eu`; entry query is unverified. |
| Materials Cloud Archive | Cloud proxy denied `archive.materialscloud.org`; record query is unverified. |
| MPtrj | Cloud proxy denied the release documentation. Figshare metadata access is pending its proposed grant. Entire dataset remains undownloaded. |
| Published datasets | Cloud proxy denied `api.datacite.org`; DOI metadata request is unverified. |
| OpenKIM | Cloud proxy denied `query.openkim.org`; metadata query is unverified. |
| NIST Interatomic Potentials Repository | Cloud proxy denied `www.ctcms.nist.gov`; repository listing is unverified. |
| Published NEP models and data | Upstream NEP model listing retrieved and cached with a pinned revision and checksum. Individual model weights and associated data remain unselected. |
| VASP pseudopotentials | Configure the authorized `VASP_PP_PATH`. |
| CP2K basis sets and pseudopotentials | Verified both upstream sample files and repeatable pinned cache lookup. Compute-side paths remain pending. |
| Previous group calculations | Configure a readable `GROUP_CALCULATIONS_DIR`. |
| Locally generated reference data | Configure a readable `LOCAL_REFERENCE_DIR`. |
| User uploads and shared files | Shared downloads directory was readable and empty. Generic local parsing and storage were exercised with repository fixtures. |

## Review in Cloud environment settings

The saved draft includes the install and startup instructions, proposed source domains, and a host-scoped `MP_API_KEY` secret declaration. The running machine still had its original restricted network policy when checked after the draft save. Review and apply the grants and securely enter the Materials Project key in environment settings. For ICSD, confirm the licensed endpoint and auth contract with the provider, then configure its exact host and secret through settings. For remote compute, supply an approved route and SSH identity through the platform or compute provider.

Run `kitchen.py check --online` with the project Python after the settings take effect. Publish the environment to make it reusable, and verify restoration in a new task. The code changes currently live in the Cloud checkout. A fresh Git checkout of upstream `main` requires these files to be integrated there before it can run the saved install script.
