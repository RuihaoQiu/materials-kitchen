# Remote model storage and runtimes

**Placement decision (2026-12-04): model weights and model execution belong on approved remote servers.** Local Windows and Codex Cloud clients retain repository metadata, selection plans, connection configuration and collected reports. They do not install model runtimes or retain checkpoint weights for execution.

The local MACE-MP-0 Small checkpoint was removed after this decision. Its ignored historical manifest records the removal; the model has not been copied to or downloaded on a remote server.

This document proposes the remote layout and setup workflow. It does not describe an already connected server or an implemented inference service. MK currently has metadata discovery/selection plans and read-only SSH/scheduler adapters. Remote download, installation and inference workers still require implementation and verification after access is provided.

## Recommended layout

Use an approved persistent filesystem on the server, with a separate scratch location for temporary job data if the cluster provides one. The path below is illustrative:

```text
<remote-storage>/materials-kitchen/
  code/                         # Git checkout of MK
  models/
    mace/
      mace-mp-0-small/
        <checkpoint-revision>/
          checkpoint.model
          manifest.json
          SHA256SUMS
          license-and-source/
  runtimes/
    <runtime-id>/
      environment/              # Python environment, or a container reference
      runtime.json              # Python/framework/CUDA/build details
      dependency-lock/
      check-evidence/
  runs/
    <run-id>/
      request.json
      inputs/
      outputs/
      logs/
      provenance.json
  cache/                        # Package/build caches, separate from model registry
```

Checkpoint directories are versioned, checksum-identified and treated as read-only after verification. Runtime installations and job outputs do not live inside them. Git stores setup specifications and runtime/adapter code, while large weights, environments, datasets and results remain outside Git.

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

## Access details needed next

- Approved SSH alias or host/user/port, plus jump-host/VPN requirements and trusted host-key fingerprint.
- Local SSH-agent/key configuration, or the corresponding Cloud environment authentication setup; private-key contents stay out of chat and Git.
- Remote persistent storage and scratch paths, scheduler/partition policy, GPU/driver details, and relevant installed modules or containers.

Once access is supplied, inspect the actual host before choosing exact runtime versions or installing software.

## References

- [uv projects and dependency management](https://docs.astral.sh/uv/guides/projects/)
- [uv and PyTorch backend selection](https://docs.astral.sh/uv/guides/integration/pytorch/)
- [Apptainer quick start](https://apptainer.org/docs/user/latest/quick_start.html)
- [Model repository discovery and selection](MODEL-REPOSITORIES.md)