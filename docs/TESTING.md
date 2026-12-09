# Regression tests

The suite runs in CI in one Linux job with Python 3.12 (`.github/workflows/ci.yml`); run it by hand on macOS or Windows for changes to paths, processes or SSH. Tests cover implemented preparation and infrastructure behavior; they do not validate scientific results or establish live provider/engine access.

## Run the suite

From the repository root:

```sh
uv sync --locked --all-extras
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

pytest-socket (`--disable-socket` in `pyproject.toml`) blocks socket use in the test process. HTTP responses and SSH/Slurm calls are mocked. Real CLI subprocess checks use only local catalog/metadata and fixture file commands, with temporary storage. No live credentials, model downloads, scientific engines, inference, or training are used. The suite returns a nonzero exit status on a failure.

The test and lint tools live in the `dev` dependency group of the committed lock. The `full` extra is required for file/analysis integration checks.

## Current coverage

| Area | Contracts checked |
| --- | --- |
| Source access | Credential precedence and redaction, approved HTTPS origins, credential isolation, bounded streams, redirects/status errors, OpenKIM POST forms, representative catalog formats, folder containment/size limits |
| Model metadata | Metadata-only routes, explicit selection, pinned tree traversal, pagination, immutable-cache integrity, mutable refresh, rate limits, LFS-size caveats, saved plans without weights |
| Storage and provenance | Layout, unique original bundles, timestamps/checksums, task-name validation, overwrite protection, pinned-sample cache validation |
| Preparation adapters | VASP/CP2K/LAMMPS/GPUMD fixture round-trips, geometry and provenance, protected destinations, no engine process |
| Output inspection | Positive/negative completion markers, including a marker at the end of a 4 MB output, NEP text headers, explicit limits on convergence claims |
| Skills | Every shell command in the `vasp-outcar` skill runs as written on ASE's real OUTCAR test file and finds the same values ASE reads (skipped without bash) |
| Compute adapters | Visibility-only inventory, SSH batch/host verification, command and module validation, engine-not-found reasons, read-only Slurm and LSF queries, unknown jobs not reported as verified, remote POTCAR counting under a validated remote root (local folder first), bounded command output and failures, cooking with faked ssh/scp (incomplete job requests never reach the cluster, queue capacity parsing and the remote script's line format, previews that change nothing and warn past a queue's run limit, POTCARs built in spec order with TITELs recorded, one submission per attempt, job ID, cancel and collected-file checksums in the ledger, collect paths confined to the run folder, remote reads limited to five read-only programs and to the run folder, quoted as single arguments and recorded with their output checksum, helper tools only when listed in the settings, each run in a new folder, POTCARs it wrote deleted with only TITEL kept, new files brought back checked against the cluster's checksum, and Claude Code asking before submit, cancel and tool-run; a parent's output reused on the cluster is copied at submit from the parent's run folder with its checksum recorded, refused while the parent's job is queued or running, when a local input has its name, or when the parent was never submitted, and the origin kept when a reused file was itself reused; a job's state as its own field and waiting until it ends; collect patterns expanded in the run folder only; files recorded from another task), mock resource reservations/refunds |
| CLI | Real subprocess file preparation/inspection, catalog/task creation, option propagation, invalid modes/parameters, pending/error statuses, offline vs explicitly requested mocked online checks |
| Source reports | Import without side effects, all catalog entries represented, missing/corrupt previous evidence, independent-source failure recovery, pinned library checks, missing parser disclosure |
| Network guard | Outbound connections are blocked in the test process |

The CP2K scaffold writes plain XYZ coordinates; its cell and periodicity remain in provenance until the input is completed. LAMMPS data needs the documented element/type mapping on readback. These tests preserve the scaffold boundaries rather than treating drafts as complete engine input sets.

The suite exercises every top-level function in the CLI, sources, models, engines, compute, and source-report modules. This is functional baseline coverage, not a claim of exhaustive branch coverage. Live service responses, licensed libraries, actual scheduler access, platform-specific installations, and scientific convergence require separate checks when available and requested.

## Maintain the baseline

When important behavior changes, add or update a regression that checks the externally useful contract, then run the full suite. Keep fixtures small and synthetic, use temporary storage and dummy credentials, and mock external access. Failure tests must check that incomplete access or invalid data cannot be reported as ready. Keep task-specific scientific protocols outside the general test suite.
