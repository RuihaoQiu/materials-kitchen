"""Reads of an attempt's run folder on the cluster are confined to it and kept on record."""

import hashlib
import json
import os
import shlex
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import RUN_DIR, TASK, FakeCluster, kitchen, submit  # noqa: F401 (fixture)

from materials_kitchen import cli, compute, cooking, tasks
from materials_kitchen.remote_reads import check_read

OUTPUT = "  free  energy   TOTEN  =       -34.81 eV\n"
NO_MATCH = 1


class ReadingCluster(FakeCluster):
    """Answers like FakeCluster; a grep finds OUTPUT, or nothing when asked for "missing"."""

    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        line = argv[-1]
        if argv[0] == "ssh" and " grep " in line:
            self.commands.append(argv)
            if "missing" in line:
                return subprocess.CompletedProcess(argv, NO_MATCH, "", "")
            return subprocess.CompletedProcess(argv, 0, OUTPUT, "")
        return super().__call__(argv, **kwargs)


@pytest.fixture
def submitted(kitchen) -> Path:  # noqa: F811
    """The kitchen's root, with attempt 1 submitted so its run folder exists."""
    submit(kitchen)
    return kitchen[0]


def read(root: Path, command: list[str], cluster: FakeCluster | None = None) -> dict:
    with patch.object(compute.subprocess, "run", side_effect=cluster or ReadingCluster()):
        return cooking.read_run_folder(root, TASK, 1, command)


def test_runs_the_command_inside_the_attempts_run_folder(submitted) -> None:
    cluster = ReadingCluster()
    read(submitted, ["grep", "-c", "General timing", "vasp/OUTCAR"], cluster)
    assert cluster.remote_lines()[-1] == f"cd {RUN_DIR} && grep -c 'General timing' vasp/OUTCAR"


def test_records_the_command_and_a_checksum_of_its_output(submitted) -> None:
    read(submitted, ["grep", "TOTEN", "vasp/OUTCAR"])
    entry = tasks.ledger_entries(submitted, TASK)[-1]
    expected = hashlib.sha256(OUTPUT.encode()).hexdigest()
    assert (entry["action"], entry["arguments"]["command"], entry["result"]["sha256"]) == (
        "remote-read",
        ["grep", "TOTEN", "vasp/OUTCAR"],
        expected,
    )


def test_returns_the_output_to_the_chef(submitted) -> None:
    assert read(submitted, ["grep", "TOTEN", "vasp/OUTCAR"])["output"] == OUTPUT


def test_a_search_that_finds_nothing_is_reported_not_refused(submitted) -> None:
    result = read(submitted, ["grep", "missing", "vasp/OUTCAR"])
    assert (result["exit"], tasks.ledger_entries(submitted, TASK)[-1]["result"]["exit"]) == (
        NO_MATCH,
        NO_MATCH,
    )


def test_shell_syntax_reaches_the_command_as_one_argument(submitted) -> None:
    cluster = ReadingCluster()
    read(submitted, ["grep", "x; rm -r .", "vasp/OUTCAR"], cluster)
    command = cluster.remote_lines()[-1].split(" && ", 1)[1]
    assert shlex.split(command) == ["grep", "x; rm -r .", "vasp/OUTCAR"]


@pytest.mark.parametrize(
    "command",
    [
        ["cat", "vasp/OUTCAR"],
        ["awk", "{print}", "vasp/OUTCAR"],
        ["grep", "x", "/etc/passwd"],
        ["grep", "x", "../attempt-2/vasp/OUTCAR"],
        ["grep", "x", "vasp/../../attempt-2/vasp/OUTCAR"],
        ["grep", "--file=/etc/passwd", "vasp/OUTCAR"],
        ["ls", "~"],
        ["head", "vasp/POTCAR"],
        [],
    ],
)
def test_other_programs_and_paths_outside_the_run_never_reach_the_cluster(
    submitted, command: list[str]
) -> None:
    cluster = ReadingCluster()
    with pytest.raises(ValueError):
        read(submitted, command, cluster)
    assert cluster.commands == []


def test_an_attempt_not_yet_submitted_has_no_run_folder_to_read(kitchen) -> None:  # noqa: F811
    with pytest.raises(ValueError, match="has not been submitted"):
        read(kitchen[0], ["ls"])


def read_on_the_command_line(root: Path, capsys, *command: str) -> str:
    os.environ["MATERIALS_STORAGE_ROOT"] = str(root)
    with patch.object(compute.subprocess, "run", side_effect=ReadingCluster()):
        assert cli.main(["remote-read", TASK, "--", *command]) == 0
    return capsys.readouterr().out


def test_options_after_the_separator_belong_to_the_remote_command(submitted, capsys) -> None:
    printed = read_on_the_command_line(submitted, capsys, "grep", "-n", "TOTEN", "vasp/OUTCAR")
    record = json.loads(printed[len(OUTPUT) :])
    assert record["command"] == ["grep", "-n", "TOTEN", "vasp/OUTCAR"]


def test_the_command_line_prints_the_output_as_plain_text_first(submitted, capsys) -> None:
    assert read_on_the_command_line(submitted, capsys, "grep", "TOTEN", "vasp/OUTCAR").startswith(
        OUTPUT
    )


def test_a_lost_connection_is_an_error_and_records_nothing(submitted) -> None:
    before = len(tasks.ledger_entries(submitted, TASK))
    refused = subprocess.CompletedProcess([], compute.SSH_FAILED, "", "Connection refused")
    with patch.object(compute.subprocess, "run", return_value=refused):
        with pytest.raises(ValueError, match="ssh failed"):
            cooking.read_run_folder(submitted, TASK, 1, ["ls"])
    assert len(tasks.ledger_entries(submitted, TASK)) == before


def test_a_file_can_be_checksummed_where_it_lies(submitted) -> None:
    cluster = ReadingCluster()
    read(submitted, ["sha256sum", "vasp/CHGCAR"], cluster)
    assert cluster.remote_lines()[-1] == f"cd {RUN_DIR} && sha256sum vasp/CHGCAR"


def test_a_refused_program_names_the_way_to_read_a_whole_file() -> None:
    with pytest.raises(ValueError, match="mk collect"):
        check_read(["cat", "vasp/OSZICAR"])
