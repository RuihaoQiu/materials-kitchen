# Regression tests

The current kitchen baseline is **82 passing tests**, verified on the local Windows/Python 3.12 shared environment on 2026-12-04. Tests cover implemented preparation and infrastructure behavior; they do not validate scientific results or establish live provider/engine access.

## Run the suite

From the repository root, after `setup_environment.py --check` has provisioned the shared environment:

```powershell
.\.venv\Scripts\python.exe -B run_tests.py
```

Linux:

```sh
.venv/bin/python -B run_tests.py
```

`run_tests.py` uses standard-library unittest and blocks socket connections in the test process. HTTP responses, SSH/Slurm calls, and installers are mocked. Real CLI subprocess checks use only local catalog/metadata and fixture file commands, with temporary storage. No live credentials, model downloads, scientific engines, inference, or training are used. The suite returns a nonzero exit status on a failure.

Standard discovery also works, although it does not add the runner's suite-wide socket guard:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

No extra test dependency is required beyond the locked shared environment. The API-only environment is insufficient for file/analysis integration checks.

## Current coverage

| Area | Contracts checked |
| --- | --- |
| Source access | Credential precedence and redaction, approved HTTPS origins, credential isolation, bounded streams, redirects/status errors, OpenKIM POST forms, representative catalog formats, folder containment/size limits |
| Model metadata | Metadata-only routes, explicit selection, pinned tree traversal, pagination, immutable-cache integrity, mutable refresh, rate limits, LFS-size caveats, saved plans without weights |
| Storage and provenance | Layout, unique original bundles, timestamps/checksums, task-name validation, overwrite protection, pinned-sample cache validation |
| Preparation adapters | VASP/CP2K/LAMMPS/GPUMD fixture round-trips, geometry and provenance, protected destinations, no engine process |
| Output inspection | Positive/negative completion markers, prefix truncation, NEP text headers, explicit limits on convergence claims |
| Compute adapters | Visibility-only inventory, SSH batch/host verification, command validation, read-only Slurm queries, bounded command output and failures, mock resource reservations/refunds |
| CLI | Real subprocess file preparation/inspection, catalog/task creation, option propagation, invalid modes/parameters, pending/error statuses, offline vs explicitly requested mocked online checks |
| Setup | API dependency/hash/source restrictions, locked shared sync, version/import/check failures, readiness and package records, optional checks |
| Source reports | Import without side effects, all catalog entries represented, missing/corrupt previous evidence, independent-source failure recovery, pinned library checks, missing parser disclosure |
| Test runner | Accidental network attempts fail the run |

The CP2K scaffold writes plain XYZ coordinates; its cell and periodicity remain in provenance until the input is completed. LAMMPS data needs the documented element/type mapping on readback. These tests preserve the scaffold boundaries rather than treating drafts as complete engine input sets.

The suite exercises every top-level function in the main CLI, source, model, equipment, shared-setup, and source-report modules. This is functional baseline coverage, not a claim of exhaustive branch coverage. Live service responses, licensed libraries, actual scheduler access, platform-specific installations, and scientific convergence require separate checks when available and requested.

## Maintain the baseline

When important behavior changes, add or update a regression that checks the externally useful contract, then run the full suite. Keep fixtures small and synthetic, use temporary storage and dummy credentials, and mock external access. Failure tests must check that incomplete access or invalid data cannot be reported as ready. Keep task-specific scientific protocols outside the general test suite.
