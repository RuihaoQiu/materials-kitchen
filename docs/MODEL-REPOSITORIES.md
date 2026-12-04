# Browse pretrained-model repositories

MK provides read-only discovery for official MACE, CHGNet, SevenNet and GPUMD/NEP repositories. The user chooses the checkpoint after reviewing its model card, license, chemistry coverage, task and runtime requirements.

These commands fetch **GitHub metadata only**. They never request checkpoint contents, Git LFS objects, release asset binaries, or model inference. Selection plans record a proposed artifact; they do not install or enable it.

## List repositories and browse choices

Use the API-only Python from the repository root:

```powershell
$mkPython = ".\.kitchen\api-env\Scripts\python.exe"
& $mkPython -B kitchen.py models repos
& $mkPython -B kitchen.py models browse mace --limit 3
& $mkPython -B kitchen.py models browse sevennet --page 1 --limit 3
& $mkPython -B kitchen.py models browse chgnet
& $mkPython -B kitchen.py models browse chgnet --path 0.3.0
& $mkPython -B kitchen.py models browse nep --limit 10
```

| Repository ID | Official source | Discovery interface |
| --- | --- | --- |
| `mace` | [ACEsuit/mace-foundations](https://github.com/ACEsuit/mace-foundations) | Releases, tags and asset metadata; the former `mace-mp` URL redirects here |
| `chgnet` | [CederGroupHub/chgnet](https://github.com/CederGroupHub/chgnet) | Version directories beneath `chgnet/pretrained` |
| `sevennet` | [MDIL-SNU/SevenNet](https://github.com/MDIL-SNU/SevenNet) | Releases and checkpoint asset metadata |
| `nep` | [brucefan1983/GPUMD](https://github.com/brucefan1983/GPUMD) | Directories beneath `potentials/nep` |

Release listings include all release assets, including possible datasets or auxiliary files. A release may have no assets. Use `next_page` and `--page` to continue; listing order is not a model recommendation. Directory listings expose `relative_path`; pass that to `--path` to browse a child directory. The directory response records a resolved commit SHA, which can be reused with `--ref` for a stable snapshot.

Metadata requests are capped at 2 MiB. Directory traversal uses nonrecursive Git trees, so even browsing a file path cannot accidentally fetch a small checkpoint embedded in a content API response. Immutable tree metadata is cached with checksums. Public GitHub rate limits or network failures may require a later retry.

## Review before choosing

The output includes official documentation or release-note links and available file names, sizes, revision identifiers, and upstream digests. It does not infer model applicability from the filename.

For each candidate, establish:

- Checkpoint-specific license and authoritative source/model card. Repository license metadata alone does not establish the weight license.
- Supported elements, configurations and training domain; intended material or molecular systems.
- Reference DFT settings and task/modality, when the checkpoint offers multiple choices.
- Predicted quantities, normalization and units; raw model outputs may differ from an ASE wrapper.
- Required framework version, checkpoint format, precision and CPU/GPU environment.
- Actual artifact size and SHA-256. Git blob sizes can describe LFS pointer files rather than the model itself; a Git blob SHA is not a file SHA-256.

## Save a selection plan

For release repositories, use an exact tag and asset name from a listing:

```powershell
# Example of command syntax; select the tag and asset after reviewing the listing.
& $mkPython -B kitchen.py models plan mace --tag RELEASE_TAG --asset EXACT_ASSET_NAME --save
```

For directory repositories, use a listed relative file path and, preferably, the resolved commit SHA:

```powershell
& $mkPython -B kitchen.py models plan chgnet --path RELATIVE_CHECKPOINT_PATH --ref RESOLVED_COMMIT_SHA --save
```

Without `--save`, the plan is printed only. With it, a unique manifest is written under `.kitchen/models/plans/` or the configured `MATERIALS_STORAGE_ROOT`. Environment credentials are not included. Plans preserve the selected source revision and artifact locator, while checkpoint license, species, domain, output units, and runtime remain unset until reviewed.

The plan states `weights_downloaded: false`, `inference_performed: false`, and `artifact_sha256_verified: false`. An upstream digest is metadata, not a completed local checksum check.

## Download and use later

No automatic model download, deserialization, framework installation, or inference operation is implemented by these commands. Once a user explicitly chooses a model and its intended use, a separate setup step can download the exact artifact, verify its checksum and license information, record the model manifest, and prepare an isolated runtime on the selected remote server.

Store model weights and install model runtimes only on approved remote servers. Local/Cloud clients keep catalogs, metadata and selection plans. See [remote runtime organization](REMOTE-RUNTIMES.md). Remote execution still requires approved server access, resource configuration, and model-specific adapters. Model selection does not authorize a scientific calculation.
## Connection readiness — 2026-12-04

All four official repositories passed repository identity and live metadata browsing checks from the local Windows checkout. MACE and SevenNet release assets were listed; CHGNet and NEP directories were listed through nonrecursive Git trees. A CHGNet child directory was also browsed at a pinned commit through the CLI. No checkpoints were downloaded, selected for use, deserialized, or executed.

The machine-readable verification record is stored locally at `.kitchen/provenance/model-repositories.json`; metadata snapshots and response checksums are under `.kitchen/cache/model-repositories/`. These runtime artifacts are ignored by Git. Model applicability, checkpoint-specific licensing, full-file checksums, and remote inference readiness remain unverified until a user chooses an artifact and runtime.
