"""Cooking on an LSF cluster: submit, status, collect and cancel, with ssh and scp faked."""

import json
import os
import re
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import compute, cooking, tasks

TASK = "demo"
REMOTE_ROOT = "/work/fixture/mk"
RUN_DIR = f"{REMOTE_ROOT}/runs/{TASK}/attempt-1"
JOB_ID = "4242"
# queue | nodes | cores per node | idle nodes | free cores | pending jobs | run limit (minutes)
QUEUE_ROWS = "v3-64|220|24|171|4148|9|86400.0\nshort|2|40|1|40|0|60.0\n"
TITELS = [
    "   TITEL  = PAW_PBE Ba_sv 06Sep2000",
    "   TITEL  = PAW_PBE Ti_sv 26Sep2005",
    "   TITEL  = PAW_PBE O 08Apr2002",
]


class FakeCluster:
    """Stands in for ssh and scp: records every command and answers like LSF would."""

    def __init__(self, fail_on: str | None = None) -> None:
        self.commands: list[list[str]] = []
        self.fail_on = fail_on

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        self.commands.append(argv)
        line = argv[-1]
        if self.fail_on and self.fail_on in line:
            return subprocess.CompletedProcess(argv, 1, "", "mkdir: File exists")
        if argv[0] == "scp" and argv[-2].startswith("fixture:"):
            Path(line).write_text("OUTCAR fixture\n")
        output = ""
        if "bsub" in line:
            output = f"Job <{JOB_ID}> is submitted to queue <v3-64>.\n"
        elif "TITEL" in line:
            output = "".join(
                f"{cooking.POTCAR_FOLDER_MARK} {folder}\n"
                + "\n".join(TITELS)
                + "\nab12cd  POTCAR\n"
                for folder in re.findall(rf"echo {cooking.POTCAR_FOLDER_MARK} (\S+)", line)
            )
        elif "bjobs" in line:
            output = f"{JOB_ID}|RUN|60\n"
        elif "bhosts" in line:
            output = QUEUE_ROWS
        elif "ls -d" in line:
            output = "eos-0.94/OUTCAR\neos-1.00/OUTCAR\n"
        elif "bkill" in line:
            output = f"Job <{JOB_ID}> is being terminated\n"
        return subprocess.CompletedProcess(argv, 0, output, "")

    def remote_lines(self) -> list[str]:
        return [argv[-1] for argv in self.commands if argv[0] == "ssh"]


@pytest.fixture
def kitchen(isolated_settings: Path) -> tuple[Path, Path]:
    os.environ.update(
        {
            "MATERIALS_SCHEDULER": "lsf",
            "MATERIALS_COMPUTE_SSH": "fixture",
            "MATERIALS_REMOTE_ROOT": REMOTE_ROOT,
        }
    )
    root = isolated_settings / "kitchen"
    (root / "tasks").mkdir(parents=True)
    tasks.create_task(root, TASK)
    inputs = tasks.attempt_folder(root, TASK, 1) / "inputs" / "vasp"
    inputs.mkdir()
    for name in ("INCAR", "KPOINTS", "POSCAR"):
        (inputs / name).write_text("fixture\n")
    (inputs / "POTCAR.spec").write_text("Ba_sv\nTi_sv\nO\n")
    return root, inputs


def job_script(folder: Path, *, queue="v3-64", cores="24", wall="2:00", extra="") -> Path:
    script = folder / "job.lsf"
    script.write_text(
        f"#!/bin/bash\n#BSUB -J demo  ## name\n#BSUB -q {queue}\n#BSUB -n {cores}\n"
        f"#BSUB -W {wall}\n{extra}cd $LS_SUBCWD\nmpirun vasp_std > vasp.log\n"
    )
    return script


def submit(kitchen, cluster=None, **script_options):
    root, inputs = kitchen
    cluster = cluster or FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        result = cooking.submit(
            root, TASK, 1, job_script(inputs, **script_options), potcar_set="potpaw_PBE"
        )
    return result, cluster


def last_entry(root: Path) -> dict:
    return tasks.ledger_entries(root, TASK)[-1]


def test_submit_records_the_job_id_and_input_checksums(kitchen) -> None:
    result, _ = submit(kitchen)
    entry = last_entry(kitchen[0])
    recorded = {Path(item["path"]).name for item in entry["inputs"]}
    assert (result["job_id"], entry["action"], entry["result"]["job_id"]) == (
        JOB_ID,
        "submit",
        JOB_ID,
    )
    assert {"INCAR", "POSCAR", "job.lsf"} <= recorded


def test_submit_runs_the_script_from_its_folder_in_a_new_run_directory(kitchen) -> None:
    _, cluster = submit(kitchen)
    lines = cluster.remote_lines()
    assert lines[0] == f"mkdir -p {REMOTE_ROOT}/runs/{TASK} && mkdir {RUN_DIR}"
    assert lines[-1] == f"cd {RUN_DIR}/vasp && bsub < job.lsf"


def test_potcar_is_assembled_in_spec_order_from_the_chosen_set(kitchen) -> None:
    _, cluster = submit(kitchen)
    library = f"{REMOTE_ROOT}/library/potcars/potpaw_PBE"
    expected = f"cat {library}/Ba_sv/POTCAR {library}/Ti_sv/POTCAR {library}/O/POTCAR > POTCAR"
    assert any(expected in line for line in cluster.remote_lines())


def test_potcar_titels_are_recorded(kitchen) -> None:
    submit(kitchen)
    potcar = last_entry(kitchen[0])["result"]["potcars"][0]
    assert (potcar["titel"], potcar["sha256"]) == ([line.strip() for line in TITELS], "ab12cd")


@pytest.mark.parametrize(
    "script_options",
    [
        {"wall": ""},
        {"cores": "4,8"},
        {"extra": "#BSUB -q v3-64\n"},
    ],
)
def test_incomplete_job_request_never_reaches_the_cluster(kitchen, script_options) -> None:
    cluster = FakeCluster()
    with pytest.raises(ValueError):
        submit(kitchen, cluster, **script_options)
    assert cluster.commands == []


def test_an_attempt_is_submitted_only_once(kitchen) -> None:
    submit(kitchen)
    with pytest.raises(ValueError, match="already submitted"):
        submit(kitchen)


def test_script_must_be_in_the_attempts_inputs(kitchen) -> None:
    root, _ = kitchen
    outside = job_script(tasks.task_folder(root, TASK) / "code")
    with pytest.raises(ValueError):
        cooking.submit(root, TASK, 1, outside, potcar_set="potpaw_PBE")


def test_potcar_spec_needs_a_chosen_set(kitchen) -> None:
    root, inputs = kitchen
    with pytest.raises(ValueError, match="--potcar-set"):
        cooking.submit(root, TASK, 1, job_script(inputs), potcar_set=None)


def test_remote_failure_stops_submission_with_its_reason(kitchen) -> None:
    with pytest.raises(ValueError, match="File exists"):
        submit(kitchen, FakeCluster(fail_on="mkdir"))
    assert last_entry(kitchen[0])["action"] != "submit"


def test_copies_use_the_scp_protocol_older_servers_accept(kitchen) -> None:
    # OpenSSH 9+ scp defaults to SFTP, which some older servers can't use to create subfolders.
    _, cluster = submit(kitchen)
    copies = [argv for argv in cluster.commands if argv[0] == "scp"]
    assert copies and all("-O" in argv for argv in copies)


def test_failed_upload_removes_the_new_run_folder_so_a_retry_can_start(kitchen) -> None:
    cluster = FakeCluster(fail_on="fixture:")
    with pytest.raises(ValueError):
        submit(kitchen, cluster)
    assert cluster.remote_lines()[-1] == f"rm -r {RUN_DIR}"


def test_run_folder_is_kept_once_bsub_has_been_called(kitchen) -> None:
    cluster = FakeCluster(fail_on="bsub")
    with pytest.raises(ValueError):
        submit(kitchen, cluster)
    assert not any(line.startswith("rm ") for line in cluster.remote_lines())


def test_every_connection_is_batch_mode_with_host_key_checking(kitchen) -> None:
    _, cluster = submit(kitchen)
    assert all(
        {"-oBatchMode=yes", "-oStrictHostKeyChecking=yes"} <= set(argv) for argv in cluster.commands
    )


def test_status_asks_the_scheduler_about_the_recorded_job(kitchen) -> None:
    submit(kitchen)
    cluster = FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        result = cooking.status(kitchen[0], TASK, 1)
    assert (result["job_id"], result["rows"]) == (JOB_ID, [f"{JOB_ID}|RUN|60"])


def test_status_before_submission_says_so(kitchen) -> None:
    with pytest.raises(ValueError, match="not been submitted"):
        cooking.status(kitchen[0], TASK, 1)


def test_cancel_kills_the_recorded_job_and_records_it(kitchen) -> None:
    submit(kitchen)
    cluster = FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        cooking.cancel(kitchen[0], TASK, 1)
    assert (cluster.remote_lines(), last_entry(kitchen[0])["action"]) == (
        [f"bkill {JOB_ID}"],
        "cancel",
    )


def test_collect_copies_named_outputs_and_records_their_checksums(kitchen) -> None:
    root, _ = kitchen
    submit(kitchen)
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        cooking.collect(root, TASK, 1, ["vasp/OUTCAR"])
    collected = tasks.attempt_folder(root, TASK, 1) / "outputs" / "vasp" / "OUTCAR"
    entry = last_entry(root)
    assert collected.read_text() == "OUTCAR fixture\n"
    assert (entry["action"], entry["outputs"][0]["path"].endswith("outputs/vasp/OUTCAR")) == (
        "collect",
        True,
    )


@pytest.mark.parametrize("name", ["../secret", "/etc/passwd", "vasp/OUT;CAR", "vasp/../../x"])
def test_collect_only_takes_plain_paths_inside_the_run(kitchen, name: str) -> None:
    submit(kitchen)
    cluster = FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        with pytest.raises(ValueError):
            cooking.collect(kitchen[0], TASK, 1, [name])
    assert cluster.commands == []


def test_submit_result_is_json_serializable(kitchen) -> None:
    result, _ = submit(kitchen)
    assert json.loads(json.dumps(result))["core_hours"] == 48


def test_queues_lists_free_capacity_per_queue(kitchen) -> None:
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        queues = cooking.queues()
    assert queues[0] == {
        "queue": "v3-64",
        "nodes": 220,
        "cores_per_node": 24,
        "idle_nodes": 171,
        "free_cores": 4148,
        "pending_jobs": 9,
        "run_limit_hours": 1440.0,
    }


def test_preview_shows_the_request_and_its_queue_and_sends_nothing(kitchen) -> None:
    root, inputs = kitchen
    cluster = FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        preview = cooking.preview(root, TASK, 1, job_script(inputs))
    assert (preview["core_hours"], preview["queue_now"]["idle_nodes"]) == (48, 171)
    assert not any("mkdir" in line or "bsub" in line for line in cluster.remote_lines())


def test_preview_warns_when_wall_time_exceeds_the_queue_limit(kitchen) -> None:
    root, inputs = kitchen
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        preview = cooking.preview(root, TASK, 1, job_script(inputs, queue="short"))
    assert any("run limit" in warning for warning in preview["warnings"])


def test_preview_warns_about_an_input_vasp_cannot_read(kitchen) -> None:
    root, inputs = kitchen
    (inputs / "KPOINTS").write_text("GaAs\nGamma-centred 12x12x12\n0\nGamma\n12 12 12\n")
    with patch.object(compute.subprocess, "run", side_effect=FakeCluster()):
        preview = cooking.preview(root, TASK, 1, job_script(inputs))
    assert any("vasp/KPOINTS line 2" in warning for warning in preview["warnings"])


def test_queue_script_prints_one_line_per_queue() -> None:
    # A real newline inside awk's printf string breaks awk on the cluster.
    assert '%s\\n"' in cooking.QUEUE_CAPACITY


def test_submit_leaves_python_caches_and_finder_files_out(kitchen) -> None:
    root, inputs = kitchen
    (inputs / "__pycache__").mkdir()
    (inputs / "__pycache__" / "run.cpython-312.pyc").write_bytes(b"cache")
    (inputs / ".DS_Store").write_bytes(b"finder")
    submit(kitchen)
    recorded = {Path(item["path"]).name for item in last_entry(root)["inputs"]}
    assert not {"run.cpython-312.pyc", ".DS_Store"} & recorded


def test_collect_expands_a_pattern_in_the_run_folder(kitchen) -> None:
    root, _ = kitchen
    submit(kitchen)
    cluster = FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        result = cooking.collect(root, TASK, 1, ["eos-*/OUTCAR"])
    copied = [argv[-2].rsplit("/", 2)[-2:] for argv in cluster.commands if argv[0] == "scp"]
    assert (copied, len(result["collected"])) == (
        [["eos-0.94", "OUTCAR"], ["eos-1.00", "OUTCAR"]],
        2,
    )


@pytest.mark.parametrize("pattern", ["../*/OUTCAR", "/etc/*", "eos-*;rm -r ./OUTCAR", "*/../x"])
def test_collect_refuses_a_pattern_that_could_leave_the_run(kitchen, pattern: str) -> None:
    submit(kitchen)
    cluster = FakeCluster()
    with patch.object(compute.subprocess, "run", side_effect=cluster):
        with pytest.raises(ValueError):
            cooking.collect(kitchen[0], TASK, 1, [pattern])
    assert cluster.commands == []


def test_potcars_of_many_run_folders_are_built_in_one_remote_command(kitchen) -> None:
    root, inputs = kitchen
    for name in ("a", "b"):
        folder = inputs / name
        folder.mkdir()
        (folder / "POTCAR.spec").write_text("Ba_sv\nTi_sv\nO\n")
    _, cluster = submit(kitchen)
    builds = [line for line in cluster.remote_lines() if "TITEL" in line]
    folders = [potcar["folder"] for potcar in last_entry(root)["result"]["potcars"]]
    assert (len(builds), folders) == (1, ["vasp", "vasp/a", "vasp/b"])


def test_submit_prints_the_job_id_first_and_each_set_of_potcars_once(kitchen) -> None:
    root, inputs = kitchen
    for name in ("a", "b"):
        (inputs / name).mkdir()
        (inputs / name / "POTCAR.spec").write_text("Ba_sv\nTi_sv\nO\n")
    result, _ = submit(kitchen)
    assert (next(iter(result)), result["potcars"]) == (
        "job_id",
        {"folders": 3, "titel_sets": [[line.strip() for line in TITELS]]},
    )
