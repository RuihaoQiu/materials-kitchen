# QiMing v2.0 (SUSTech CCSE)

What the agent found on the owner's first cluster, checked read-only on 2026-12-06. Recheck anything a task depends on, since modules, queues and limits change. No secrets belong here. Addresses, account names and paths specific to the owner are in `qiming.local.md` next to this file, which Git ignores; read it too if it exists.

Source: CCSE's *Quick Start for Supercomputers (Version 2024.0)*, and commands run on the login node.

## Reaching it

- The login nodes are on SUSTech's internal network. Their address and port are in the owner's SSH config under the alias `qiming`, and `.env` has `MATERIALS_COMPUTE_SSH=qiming`.
- Off campus, the route is the **EasyConnect** VPN. Other VPNs or proxy tunnels on the same machine can capture the route; the owner's known conflicts are in `qiming.local.md`.
- Check the route with `route -n get $(ssh -G qiming | awk '/^hostname /{print $2}')`. It is working when the interface is a `utun` tunnel, not `en0`.
- **Login:** the server offers only `password` and `gssapi`, not `publickey`. The owner's key is in `authorized_keys`, but it is unused until CCSE enables key login.
- **Sessions:** the owner opens a shared connection with `ssh -fN qiming` (`ControlPersist 12h`). Check it with `ssh -O check qiming`. If it is closed, ask the owner to open it. Never ask for, type or store the password.
- The server's SSH is older and prints a "post-quantum key exchange" warning; it is harmless.
- **Copying folders:** OpenSSH 9+ `scp` uses SFTP by default, and this server then cannot create subfolders ("realpath … No such file"). MK copies with `scp -O`; do the same for any manual copy (found 2026-12-06, fixed in PR #22).

## Scheduler

- **LSF:** IBM Spectrum LSF 10.1 (`bsub < job.lsf`, `bjobs`, `bkill`, `bqueues`). `.env` has `MATERIALS_SCHEDULER=lsf`.
- `bqueues -u $USER` (on the cluster) lists the queues the owner may use. Queue load changes by the hour: on 2026-12-06, `38` had about 900 jobs waiting while `52` and `9654` had almost none.
- **Run limits:** most queues allow 336 h; `v3-64` showed 1440 h in `mk queues` on 2026-12-06. Check a queue with `bqueues -l QUEUE | grep RUNLIMIT -A1`.
- **CPU labels:** LSF reports host model `Intel_E5` even for the EPYC 9654 node (found by md-chef, 2026-12-06), so the label doesn't tell you the CPU.
- **Fees** differ by queue: <https://hpc.sustech.edu.cn/business/chargingstandard.html>. The owner chooses the queue and the budget.
- **Job script examples:** `/share/examples/exam1`–`exam4`. CCSE's VASP template is `/share/apps/vasp/vasp.6.3.0_amd/amd.7773x.lsf`:
  ```sh
  #BSUB -q 73x
  #BSUB -n 128
  #BSUB -R "span[ptile=128]"
  module load vasp/6.3.0_amd
  cd $LS_SUBCWD
  mpirun -np 128 /share/apps/vasp/vasp.6.3.0_amd/bin/vasp_gam > $LSB_JOBID.log 2>&1
  ```
  Use `vasp_std` for a k-point mesh; `vasp_gam` is Γ-only.

### Running with MK on v3-64

The owner picks the queue and time for each job after seeing `mk queues` and the agent's estimate; `v3-64` is often a good fit for small VASP jobs because it usually has many idle nodes (174 of 220 on 2026-12-06). Its nodes are Xeon E5 v3, 24 cores and 64 GB each. The VASP build for them is `vasp.6.3.0-e5`, which has no module; load the three modules from CCSE's own `v3-64` test (`/share/apps/vasp/vasp.6.3.0-e5/vasp_test/test_e5.lsf`). With them every library resolves. The first MK runs on this build finished normally on 2026-12-06 (task `si-lattice-pbe`, attempts 2 and 3: 2-atom Si, 24 cores, about 5 s of VASP time and 10–15 s in LSF).

The agent writes the job script into the attempt's inputs, next to INCAR. MK only reads `-q`, `-n` and `-W`, and requires all three:

```sh
#!/bin/bash
#BSUB -J batio3-a1
#BSUB -q v3-64
#BSUB -n 24
#BSUB -R "span[ptile=24]"
#BSUB -W 2:00
#BSUB -o %J.out
#BSUB -e %J.err
cd $LS_SUBCWD
module purge
module load compiler/2022.1.0 mpi/2021.6.0 mkl/2022.2.0
mpirun -machinefile $LSB_DJOB_HOSTFILE -np 24 /share/apps/vasp/vasp.6.3.0-e5/bin/vasp_std > vasp.log 2>&1
```

Then `mk preview TASK attempts/N/inputs/vasp/job.lsf`, and after the owner approves: `mk submit TASK attempts/N/inputs/vasp/job.lsf --potcar-set potpaw_PBE`, then `mk status TASK`, and `mk collect TASK vasp/OUTCAR vasp/CONTCAR vasp/vasp.log`.

## Engines

| Engine | Load | Executable | Notes |
| --- | --- | --- | --- |
| VASP 6.3.0 | `module load vasp/6.3.0_amd` | `vasp_std`, `vasp_gam`, `vasp_ncl` | Built for AMD EPYC: queues `73x`, `63`, `52` |
| VASP, other builds | none; use the full path | `/share/apps/vasp/<build>/bin/` | `vasp.6.3.0_IceLake` (queue `38`), `-e5` and `-e7` (Xeon E5/E7 queues), `-vtst197-*`, `6.3.2_gpu` |
| CP2K 2024.1 | `module load cp2k/2024.1_oneapi-il` | `cp2k.psmp` | Also 9.1 and 2023.1. Basis and potential files are in `/share/apps/cp2k/<build>/data/` |
| LAMMPS 2022.6 | `module load lammps/2022.6_oneapi-il` | `lmp_mpi` | IceLake build, for queue `38`. Packages include MANYBODY, KSPACE, REAXFF, ML-QUIP, KIM and PYTHON. No ML-PACE, ML-SNAP or NEP |
| LAMMPS 2022.6 (E5) | `module load lammps/2022.6_oneapi-e5` | `lmp_mpi` | For `v3-64`; CCSE's test job is `/share/apps/lammps/testjob/lammps-e5-2022.lsf`. Ran `eam/alloy` with the `econserve` thermo keyword on 2026-12-06 (task `cu-eam-md`: 864 atoms, 4 cores, 20 ps in 11 s, about 150 ns/day) |
| Quantum ESPRESSO 7.3 | `module load qe/il-7.3_oneapi` | | |

- **Not installed:** GPUMD, vaspkit and pymatgen. ASE is only in the MACE runtime below.
- **Available for building:** CUDA (up to 12.4), `python/anaconda3/2022.10` (Python 3.9), and Singularity 3.7. The system `python3` is 3.6.
- **Downloads from the login node (2026-12-06):**
  - Fast: PyPI, `repo.anaconda.com`, `conda.anaconda.org`, GitHub pages and `codeload.github.com`.
  - Stall: GitHub release files, for example uv's tarball. A resumable `curl -C - --speed-limit 1000 --speed-time 30` in a retry loop got the 79 MB MACE checkpoint in about a minute.
  - Time out: `huggingface.co`. `hf-mirror.com` answers.

## Runtimes

| Runtime | Python | Contents | Notes |
| --- | --- | --- | --- |
| `runtimes/mace-0.3.17-torch-2.15.0-cpu-py311` | `bin/python` in that folder | mace-torch 0.3.17, PyTorch 2.15.0+cpu, ASE 3.30.0, e3nn 0.4.4 | Built 2026-12-06 with the owner's approval, by `runtimes/tools/setup-mace-cpu.sh`. uv 0.13.13 came from its PyPI wheel and Python 3.11.18 from conda-forge (`runtimes/python/cpython-3.11`), because GitHub release downloads stall. Pinned in `requirements.lock`, described in `runtime.json`. Checked: imports only, with AVX512 on the login node. No model has been loaded or run. The login shell sets `TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD`, so `torch.load` unpickles fully (e3nn warns on import; seen 2026-12-06); check a checkpoint's sha256 before loading it |

## Models

| Checkpoint | Path under `$MATERIALS_REMOTE_ROOT/models/` | Notes |
| --- | --- | --- |
| MACE-MP-0b3 medium | `mace/mace-mp-0b3-medium/mace_mp_0b3/mace-mp-0b3-medium.model` | Downloaded on 2026-12-06 from the `mace_mp_0b3` GitHub release (MIT). The size matches the release metadata. Upstream gives no checksum; ours is in `SHA256SUMS`, with the details in `manifest.json`. Read-only. Runs with the MACE runtime above. Not yet loaded or run |
- Ask the owner before installing anything.
- `.env` holds the module and executable settings, so `mk remote-inventory` finds VASP, CP2K and LAMMPS.

## POTCARs

- **Location:** the research group's PBE library is copied to `$MATERIALS_REMOTE_ROOT/library/potcars/potpaw_PBE` (334 folders, 332 with a POTCAR), from a copy held by a colleague in the same group.
- The only other POTCARs are the testsuite copies inside the VASP builds; they are not a library.
- **Which release:** not established. For example, `Ti_sv` is `PAW_PBE Ti_sv 26Sep2005` and `Si` is `PAW_PBE Si 05Jan2001`. Quote the TITEL lines in `decisions.md`; `mk submit` records them.
- `mk source-report` and `mk check --online` count them over SSH (`vasp-potcar`), by name only.

## Storage

| Path | Use |
| --- | --- |
| `$MATERIALS_REMOTE_ROOT` (under your home) | MK's remote root (`MATERIALS_REMOTE_ROOT`): `library/`, `models/`, `runtimes/` and `runs/`. Runs stay here, not in scratch (owner's choice, 2026-12-06) |
| Home (`/work/<user>`) | In the research group's shared quota (about 24 of 27 TB used on 2026-12-06). Check with `mmlsquota -g <group> --block-size auto` |
| `/scratch` | For running jobs. Files are deleted after 8 days. No personal scratch folder exists yet. MK doesn't use it |

Don't run calculations on the login node.
