# Remote model storage and runtimes

**Placement decision (2026-12-04): model weights and model execution belong on approved remote servers.** Local and cloud agent clients retain repository metadata, selection plans, connection configuration and collected reports. They do not install model runtimes or retain checkpoint weights for execution.

The local MACE-MP-0 Small checkpoint was removed after this decision. Its ignored historical manifest records the removal; the model has not been copied to or downloaded on a remote server.

**Layout decision (2026-12-06): the Mac keeps knowledge and records, the cluster keeps anything heavy or licensed and does the running.**

| Where | What |
| --- | --- |
| Mac, in the repository | MK's code, skills (`.agents/skills/`), docs including one page per cluster (`docs/clusters/`), `.env` |
| Mac, in ignored `.kitchen/` | Tasks (plan, decisions, report, ledger), saved source bundles, model metadata and selection plans, small collected outputs |
| Cluster, under `MATERIALS_REMOTE_ROOT` | Licensed libraries, model weights, runtimes and runs |

MK runs on the Mac and drives the cluster over SSH, so the cluster holds no copy of MK's code. The root is a folder the owner chooses, often in their home, set in `.env` ([cluster notes](clusters/GUIDE.md)):

```text
<MATERIALS_REMOTE_ROOT>/
  library/
    potcars/<set>/<element>/POTCAR   # licensed; counted by name, never read by MK
  models/<family>/<name>/<revision>/  # checkpoint, manifest.json, SHA256SUMS; read-only once checked
  runtimes/<runtime-id>/              # Python environment or GPUMD build, runtime.json, lock
  runs/<task>/attempt-N/              # inputs, job script, outputs, logs
```

Today MK uses `library/potcars` (the `vasp-potcar` source counts POTCARs there over SSH when `VASP_PP_PATH` is unset). `models/`, `runtimes/` and `runs/` exist but nothing writes to them yet: downloads, runtime installation, job submission and inference still need implementing and verifying, each with the owner's approval.

Checkpoint folders are versioned, checksum-identified and treated as read-only after verification. Runtimes and run outputs never live inside them. Git keeps setup specifications and adapter code; weights, environments, datasets and results stay out of Git.

## Runtime granularity

Create a runtime for each compatible framework/version/accelerator stack, rather than one per checkpoint:

| Runtime family | Typical contents | Notes |
| --- | --- | --- |
| MACE | Compatible Python, PyTorch, mace-torch, ASE | Multiple compatible MACE checkpoints can share it |
| CHGNet | Compatible Python, PyTorch, CHGNet and its structure dependencies | Older checkpoints may need a separately pinned stack |
| SevenNet | Compatible Python, PyTorch and SevenNet | LAMMPS integration and compiled extensions are separate build requirements |
| NEP / GPUMD | Verified GPUMD executable and compatible GPU/CUDA stack | Model-format support must match the actual engine version |

Choose exact versions after inspecting the server's OS, GPU architecture, driver, available modules, compiler/MPI stack and scheduler. A runtime ID must identify the resolved stack; avoid mutable names such as `latest`. Separate CPU and CUDA builds where needed. A checkpoint's existence or framework import does not establish compatibility.

Start with isolated Python environments and dependency locks where the server supports them. Use uv's explicit PyTorch backend/index configuration to select the appropriate CPU/CUDA build. On managed HPC systems, use site modules and an Apptainer image when that is the supported deployment method. Record container digests and bind mounts if containers are used; do not assume Docker, root access, Apptainer or GPU availability.

## Model-to-runtime mapping

Each selected model needs a manifest containing:

- Repository, release/revision, exact asset identifier, source URL, license reference, checkpoint size and SHA-256.
- Supported elements, training domain, reference method/task and documented limitations.
- Supported output quantities, units, normalization, stress sign/component conventions and precision.
- Server alias, checkpoint path and compatible runtime ID.
- Separate states for download, checksum, runtime/import check, checkpoint loading, inference check and scientific validation.

Leave unknown values explicit. A Git blob SHA is distinct from a checkpoint SHA-256. If the source supplies no independent digest, record that limitation alongside the locally calculated hash. Preserve historical provenance when a file is removed or relocated.

## Provisioning sequence

1. Verify the approved SSH route, host identity, storage permissions and available resources using read-only checks.
2. Resolve the user-selected checkpoint and its requirements using metadata/model cards.
3. Download the exact artifact on the remote server into a temporary staging file. Verify size and any available upstream digest, calculate a local checksum, then register the versioned artifact. Restricted-network servers may need an approved transfer route.
4. Build one isolated compatible runtime, recording its setup commands and resolved dependency/build versions. Inspect imports and hardware visibility without running a model.
5. Once specifically authorized, test checkpoint loading and a small fixed-structure prediction. Keep prediction, structure relaxation and MD as separate operations.
6. Validate scientific applicability against appropriate reference data before research use. A successful load or prediction is infrastructure evidence only.

## Initial execution interface

Use SSH plus batch jobs first; a continuously running HTTP model service is optional for a later high-throughput workload.

For a future prediction request, MK would select the approved server, checkpoint manifest and runtime; transfer the input and a structured request; submit a job through the actual scheduler; and collect output and provenance. On a cluster, scientific work must use the allocated compute nodes under site policy.

Each job should specify the input checksum, model checksum, runtime ID, requested properties, device, precision, and time/resource limits. Load a model once per batch when appropriate. Workers must use the explicitly registered local checkpoint path rather than convenience defaults that silently download another model. Record prediction units, framework versions, scheduler job ID, timing, resource usage and errors.

Checkpoint-loading checks deserialize model data and must use a reviewed source and compatible loader. Loading, inference, MD and training are not performed by model repository browsing commands.

## Connected clusters

Access, scheduler, modules and storage for each connected cluster are in `docs/clusters/`. Inspect the actual host before choosing exact runtime versions or installing anything.

## References

- [uv projects and dependency management](https://docs.astral.sh/uv/guides/projects/)
- [uv and PyTorch backend selection](https://docs.astral.sh/uv/guides/integration/pytorch/)
- [Apptainer quick start](https://apptainer.org/docs/user/latest/quick_start.html)
- [Model repository discovery and selection](MODEL-REPOSITORIES.md)