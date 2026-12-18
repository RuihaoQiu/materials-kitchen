---
name: kitchen-setup
description: Set up Materials Kitchen for a new owner, a new machine or a new cluster - install, the owner's API keys, the SSH connection, finding engines, queues and POTCARs, and writing the cluster's local note. Use when the owner asks to set up, get started or connect a cluster, or when a check fails because something is not configured.
---

# Setting up the kitchen

Setup has three levels. Ask the owner how far they want to go, stop there, and say what each finished level lets them do. Setup only installs the local environment and runs read-only checks: it runs no calculation, downloads no model weights, and installs nothing on a cluster without the owner's approval. It needs no task.

**Secrets stay with the owner.** For each API key, token or password, tell the owner the variable name and that it goes in `.env` at the repository root; they type it themselves. Never ask for a secret in chat, never print or read `.env`, and check a key only with the probe that uses it. Give the owner the exact non-secret lines to add to `.env` as well, rather than editing the file.

## Level 1: look around

```sh
uv sync --locked --all-extras
uv run mk check
```

`mk check` should report `local` as passed. Engines show as awaiting access on a laptop; that is expected. If uv is missing, point the owner to <https://docs.astral.sh/uv/>; uv installs Python 3.12 itself if needed.

The owner can now browse sources and models (`mk catalog`, `mk models browse mace`), plan tasks, and prepare inputs from their own structure files.

## Level 2: fetch data

1. If `.env` is missing, `cp .env.example .env`. Never overwrite an existing one.
2. The Materials Project key is free: the owner gets it from their Materials Project dashboard and adds `MP_API_KEY=...`. Check it with `uv run mk source mp`.
3. The other public sources need no key. `uv run mk source-report` probes them all and saves small samples; read each source's status, since a finished run does not mean every source answered.
4. Licensed or private sources (ICSD, group folders, local references) need settings the owner chooses; see `docs/CONFIGURATION.md`.
5. `uv run mk settings` shows which settings are set and where (environment or `.env`), without their values.

The owner can now fetch structures and reference data, each saved with its provenance.

## Level 3: run jobs on a cluster

Ask first: a short name for the cluster (it becomes the SSH alias and the note's name), the scheduler, whether it needs a VPN, and which engine licences the owner holds. Read `docs/clusters/GUIDE.md`, the general guide to how MK uses a cluster.

**Slurm:** MK submits, cancels and reads jobs, but this has been tested only against a stand-in scheduler. Job state and use come from `sacct`, so check that `sacct` works on the cluster. Tell the owner that their first job is also the first real test, and keep it small.

1. **SSH alias.** Give the owner a block for their `~/.ssh/config`:
   ```
   Host NAME
       HostName LOGIN_HOST
       User ACCOUNT
       ControlMaster auto
       ControlPath ~/.ssh/cm-%r@%h:%p
       ControlPersist 12h
   ```
   The owner connects once in their own terminal and accepts the host key only after comparing its fingerprint with the one the cluster publishes. Never turn off host-key checking.
2. **Connection.** The owner opens it with `ssh -fN NAME`, typing any password or one-time code themselves. Check it with `ssh -O check NAME`. If the route fails, check whether the VPN is on and whether another VPN or proxy captures the route.
3. **Settings.** The owner adds `MATERIALS_COMPUTE_SSH=NAME`, `MATERIALS_SCHEDULER=lsf` (or `slurm`) and `MATERIALS_REMOTE_ROOT=/absolute/folder`. The remote root is a folder the owner chooses, under their home or project space; ask before creating it.
4. **Look around, read-only:**
   ```sh
   uv run mk scheduler              # queues or partitions
   uv run mk queues                 # free capacity and run limits
   uv run mk remote-inventory       # engines MK can find
   ssh NAME 'module avail 2>&1 | head -150'
   ```
   For each engine, find the module (or the full path of builds without one) and which queues each build suits; the cluster's own example job scripts are the best evidence. Give the owner the `REMOTE_<ENGINE>_MODULE` and `REMOTE_<ENGINE>_EXECUTABLE` lines, then run `mk remote-inventory` again. For a helper tool the owner wants chefs to use (vaspkit, for example), give a `REMOTE_TOOL_<NAME>=/full/path` line.
5. **POTCARs**, if the owner holds a VASP licence. The library belongs in `$MATERIALS_REMOTE_ROOT/library/potcars/<set>/<element>/POTCAR`; the owner decides where it comes from. Check it with `uv run mk source vasp-potcar`. Read nothing in a POTCAR but its `TITEL` and `ENMAX` lines, and never copy one off the cluster.
6. **The cluster note.** Write `docs/clusters/NAME.local.md` with what you found, each fact dated:
   - how to reach the cluster: VPN, and any known conflicts
   - the scheduler, its queues, the CPU and cores per node of each queue, and run limits
   - the engines: module or path, executable, the queues each build suits, and missing packages
   - the POTCAR library: where it is and which release
   - storage: the home quota and the scratch deletion policy

   Addresses, account names and personal paths go only in this file, which Git ignores.

The owner can now have chefs submit jobs within a compute allowance the owner sets. Building a machine-learning runtime on the cluster is a separate step that needs the owner's approval (`docs/REMOTE-RUNTIMES.md`).

## Report

Tell the owner which levels are done, the result of each check, what waits on them (a key, the VPN, a licence, a folder), and what you did not check.
