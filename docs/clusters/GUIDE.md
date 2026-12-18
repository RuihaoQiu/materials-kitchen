# Using a cluster with MK

How MK and the chefs work with one remote cluster: reaching it, the scheduler, engines, runtimes, POTCARs and storage. This guide is general. Everything specific to the owner's cluster (addresses, accounts, queues, modules, builds, runtimes, paths) is in its own note, `NAME.local.md` next to this file, which the `kitchen-setup` skill writes and Git ignores. Read both before remote work. Put each new fact you learn about the cluster in the local note, with its date. Never put secrets in either file.

## Reaching it

- The owner's SSH config holds the cluster under an alias, and `.env` names it: `MATERIALS_COMPUTE_SSH=ALIAS`.
- A cluster on an internal network usually needs a VPN. Other VPNs or proxy tunnels on the same machine can capture its route. Check the route with `route -n get $(ssh -G ALIAS | awk '/^hostname /{print $2}')`: it is working when the interface is the VPN's tunnel, not the normal network.
- **Sessions:** the owner opens a shared connection with `ssh -fN ALIAS` (with `ControlMaster` and `ControlPersist` in the SSH config). Check it with `ssh -O check ALIAS`. If it is closed, ask the owner to open it. Never ask for, type or store a password.
- Keep strict host-key checking. Never turn it off to get past an error.
- **Copying folders:** OpenSSH 9+ `scp` uses SFTP by default, and some older servers then cannot create subfolders ("realpath … No such file"). MK copies with `scp -O`; do the same for any manual copy.

## Scheduler

- `.env` sets `MATERIALS_SCHEDULER=lsf` or `slurm`.
- `mk queues` lists the queues with their free capacity and run limits. The owner picks the queue and time for each job after seeing it and your estimate. There is no standing budget.
- Queues often differ in CPU, and a scheduler's host-model label may not tell you the CPU. Find out which build each queue needs before writing a job script; the cluster's own example job scripts are the best evidence.
- **Fees** often differ by queue. The owner chooses the queue and the budget.

### A job script MK accepts

The chef writes the job script into the attempt's inputs, next to the engine's input files. MK reads only the queue, the core count and the time limit, and requires all three. For LSF:

```sh
#!/bin/bash
#BSUB -J TASK-aN
#BSUB -q QUEUE
#BSUB -n CORES
#BSUB -R "span[ptile=CORES_PER_NODE]"
#BSUB -W HH:MM
#BSUB -o %J.out
#BSUB -e %J.err
cd $LS_SUBCWD
module purge
module load MODULES_FOR_THIS_BUILD
mpirun -np CORES /path/to/vasp_std > vasp.log 2>&1
```

Then `mk preview TASK attempts/N/inputs/vasp/job.lsf`. Within the owner's allowance (or after the owner approves the job in chat): `mk submit TASK attempts/N/inputs/vasp/job.lsf --potcar-set potpaw_PBE`, then `mk status TASK`, and `mk collect TASK vasp/OUTCAR vasp/CONTCAR vasp/vasp.log vasp/JOBID.out`. The `.out` file is LSF's job report; collecting it records what the job used.

On a Slurm cluster, MK reads `--partition`, `--ntasks` (times `--cpus-per-task`, if given) and `--time` from the `#SBATCH` lines before the first command:

```sh
#!/bin/bash
#SBATCH --job-name=TASK-aN
#SBATCH --partition=PARTITION
#SBATCH --ntasks=CORES
#SBATCH --time=HH:MM:SS
#SBATCH --output=%j.out
module purge
module load MODULES_FOR_THIS_BUILD
srun /path/to/vasp_std > vasp.log 2>&1
```

Slurm starts the job in the folder it was submitted from, which MK makes the script's folder. `mk collect` asks `sacct` what the job used once it has ended, so the `.out` file is only the job's own output.

## Engines

- Record each engine in the local note: the module to load (or the full path, for builds without one), the executable, the queues it suits, and anything it lacks, such as a LAMMPS package or a VASP patch.
- `.env` holds the module and executable settings (`REMOTE_VASP_MODULE`, `REMOTE_VASP_EXECUTABLE`, and likewise for the other engines), so `mk remote-inventory` can find them.
- Name the exact build in the task's `decisions.md`, and check it has what the input needs before writing a job script around it.
- Ask the owner before installing anything on the cluster.

## Runtimes and models

- Machine-learning runtimes and model weights live on the cluster under `$MATERIALS_REMOTE_ROOT/runtimes/` and `$MATERIALS_REMOTE_ROOT/models/`, never on the laptop. See [remote runtimes](../REMOTE-RUNTIMES.md) for the layout.
- Build each runtime with a script kept next to it on the cluster. Pin its packages in a lock file, describe it in `runtime.json`, and record a model's sha256 before loading it.
- Login nodes often reach PyPI and conda quickly but stall on GitHub release files or time out on Hugging Face. A resumable `curl -C - --speed-limit 1000 --speed-time 30` in a retry loop gets large files through; record the mirror you used.

## POTCARs

- POTCARs are licensed. Keep the library on the cluster under `$MATERIALS_REMOTE_ROOT/library/potcars/`, and never copy one off it.
- You may read only the `TITEL` and `ENMAX` lines, to record the version and choose ENCUT. Quote the TITEL lines in `decisions.md`; `mk submit` records them too.
- `mk source-report` and `mk check --online` count the library over SSH, by name only.

## Storage

- `MATERIALS_REMOTE_ROOT` is MK's one folder on the cluster. It holds `library/`, `models/`, `runtimes/` and `runs/`, with one folder per submitted attempt in `runs/TASK/attempt-N`.
- Scratch file systems often delete old files. Check the policy before putting runs there.
- Check the quota before large runs.

Don't run calculations on the login node.
