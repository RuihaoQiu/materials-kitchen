"""A chef reads a library POTCAR's TITEL and ENMAX on record, and nothing else of it."""

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from test_cooking import REMOTE_ROOT, TASK, FakeCluster, kitchen  # noqa: F401 (fixture)

from materials_kitchen import cli, compute, potcars, tasks

LIBRARY = f"{REMOTE_ROOT}/{compute.POTCAR_LIBRARY}/potpaw_PBE"
GREP_OUTPUT = (
    f"{LIBRARY}/Si/POTCAR:   TITEL  = PAW_PBE Si 05Jan2001\n"
    f"{LIBRARY}/Si/POTCAR:   ENMAX  =  245.345; ENMIN  =  184.009 eV\n"
    f"{LIBRARY}/O_h/POTCAR:   TITEL  = PAW_PBE O_h 06Feb2004\n"
    f"{LIBRARY}/O_h/POTCAR:   ENMAX  =  765.000; ENMIN  =  573.750 eV\n"
)


class LibraryCluster(FakeCluster):
    def __call__(self, argv: list[str], **kwargs) -> subprocess.CompletedProcess:
        if argv[0] == "ssh" and "ENMAX" in argv[-1]:
            self.commands.append(argv)
            return subprocess.CompletedProcess(argv, 0, GREP_OUTPUT, "")
        return super().__call__(argv, **kwargs)


def potcar_info(root: Path, elements: list[str], cluster: FakeCluster | None = None) -> dict:
    with patch.object(compute.subprocess, "run", side_effect=cluster or LibraryCluster()):
        return potcars.library_info(root, TASK, 1, "potpaw_PBE", elements)


def test_gives_each_elements_titel_and_enmax(kitchen) -> None:  # noqa: F811
    info = potcar_info(kitchen[0], ["Si", "O_h"])["elements"]
    assert info == {
        "Si": {"titel": "PAW_PBE Si 05Jan2001", "enmax_eV": 245.345},
        "O_h": {"titel": "PAW_PBE O_h 06Feb2004", "enmax_eV": 765.0},
    }


def test_greps_only_the_titel_and_enmax_lines_of_the_named_files(kitchen) -> None:  # noqa: F811
    cluster = LibraryCluster()
    potcar_info(kitchen[0], ["Si", "O_h"], cluster)
    assert cluster.remote_lines() == [
        f"grep -H -E 'TITEL|ENMAX' {LIBRARY}/Si/POTCAR {LIBRARY}/O_h/POTCAR"
    ]


def test_is_recorded_in_the_tasks_ledger(kitchen) -> None:  # noqa: F811
    potcar_info(kitchen[0], ["Si"])
    entry = tasks.ledger_entries(kitchen[0], TASK)[-1]
    assert (entry["action"], entry["arguments"]["elements"]) == ("potcar-info", ["Si"])


@pytest.mark.parametrize("name", ["../Si", "Si/POTCAR", "Si;ls"])
def test_refuses_a_name_that_is_not_a_plain_element_name(kitchen, name: str) -> None:  # noqa: F811
    cluster = LibraryCluster()
    with pytest.raises(ValueError, match="not a plain"):
        potcar_info(kitchen[0], [name], cluster)
    assert cluster.commands == []


def test_the_command_line_takes_the_set_then_the_elements(kitchen, capsys) -> None:  # noqa: F811
    os.environ["MATERIALS_STORAGE_ROOT"] = str(kitchen[0])
    with patch.object(compute.subprocess, "run", side_effect=LibraryCluster()):
        assert cli.main(["potcar-info", TASK, "potpaw_PBE", "Si"]) == 0
    assert json.loads(capsys.readouterr().out)["elements"]["Si"]["enmax_eV"] == 245.345
