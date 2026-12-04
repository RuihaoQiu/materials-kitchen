# Local source connection readiness — 2026-12-03

Observed on this Windows checkout. This report is separate from READINESS.md, which describes the earlier Cloud setup.
Small read-only metadata/index queries and sample downloads only; no material-specific searches or scientific workloads were performed in this check.
MP, NOMAD and AFLOW reuse their dated earlier verification reports and were not retested in this pass.

| Source | Status | Evidence or missing requirement |
| --- | --- | --- |
| mp | previously verified; not retested | .kitchen\provenance\mp-access-check.json |
| nomad | previously verified; not retested | .kitchen\provenance\nomad-access-check.json |
| aflow | previously verified; not retested | .kitchen\provenance\aflow-access-check.json |
| cod | incomplete | ReadTimeout for www.crystallography.net |
| materials-cloud | verified | public archive metadata |
| mptrj | metadata verified | dataset release and file manifest |
| published | verified | DataCite DOI metadata |
| kim | verified | one-model metadata query |
| nist | verified | repository index retrieval |
| nep | verified | pinned model-listing README |
| cp2k-data | verified | pinned basis-set and pseudopotential files |
| icsd | pending | configure licensed ICSD_API_URL and provider authentication |
| vasp-potcar | pending | configure VASP_PP_PATH |
| group | pending | configure GROUP_CALCULATIONS_DIR |
| local-reference | pending | configure LOCAL_REFERENCE_DIR |
| uploads | verified local directory | Windows default directory access; selected-folder listing and fixture read; path containment |
| cp2k-compute-library | pending | remote compute and CP2K_DATA_DIR not configured; public file checks are separate |
| aflow-prototypes | verified index retrieval | https://aflow.org/prototype-encyclopedia/; index only; individual prototype retrieval untested |

## Limits and next access requirements

- COD timed out on both HTTPS www and apex endpoints. Retrieval remains incomplete; the API-only environment also lacks the ASE CIF parser.
- Materials Cloud: one archive record retrieved. Individual dataset-file downloads were not tested.
- MPtrj: Figshare release metadata and file manifest retrieved. The approximately 12.2 GB JSON dataset was not downloaded.
- Published datasets: a DataCite DOI metadata query worked; this does not verify every publisher or dataset host.
- OpenKIM: one model metadata record retrieved. NIST: repository index retrieved. NEP: pinned model-listing README retrieved and checksum-verified. Individual models and engine compatibility remain untested.
- CP2K: pinned public basis and pseudopotential files passed checksum checks. A remote CP2K installation and its library configuration remain pending.
- ICSD requires the licensed API endpoint and provider authentication contract. Configure secrets through environment settings when supplied.
- Group, local reference and licensed VASP libraries require approved mounted paths. No remote engine or compute connection was attempted.
- Windows local uploads now default to `.kitchen/uploads`; override with MATERIALS_UPLOAD_DIR. Temporary-fixture folder access passed; no user data was copied.

## Reproduce

```powershell
.\.kitchen\api-env\Scripts\python.exe -B check_sources.py
```

Detailed machine-readable evidence, raw samples, checksums and timestamps are saved under `.kitchen/provenance/source-connections.json` and `.kitchen/raw/`. These artifacts stay outside Git.
