"""`mk` command contracts: exit codes, option checks, provenance safety and dispatch."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from materials_kitchen import checks, cli, compute, engines, sources
from materials_kitchen.paths import FIXTURES_DIR

SUBPROCESS_TIMEOUT_SECONDS = 30


def invoke(capsys: pytest.CaptureFixture, *arguments: str) -> tuple[int, dict]:
    code = cli.main(list(arguments))
    return code, json.loads(capsys.readouterr().out)


def invoke_expecting_usage_error(capsys: pytest.CaptureFixture, *arguments: str) -> str:
    with pytest.raises(SystemExit) as stopped:
        cli.main(list(arguments))
    assert stopped.value.code == cli.USAGE_ERROR
    return capsys.readouterr().err


@pytest.fixture
def quiet_check():
    """Stub the slow and host-dependent parts of `mk check`."""
    with (
        patch.object(checks, "run_local_checks", return_value={"status": "passed"}),
        patch.object(engines, "inventory", return_value={}),
        patch.object(compute, "scheduler_check", return_value={"status": "pending"}),
    ):
        yield


def test_catalog_lists_interfaces_without_network_or_processes(capsys) -> None:
    with (
        patch.object(sources.HttpSource, "fetch", side_effect=AssertionError("network")),
        patch.object(compute, "read_command", side_effect=AssertionError("process")),
    ):
        code, result = invoke(capsys, "catalog")
    assert code == 0
    assert set(result["sources"]) == set(sources.CATALOG)
    assert "vasp" in result["backends"] and "mace" in result["model_repositories"]


def test_saved_url_query_tokens_stay_out_of_provenance(capsys, storage_root: Path) -> None:
    sample = sources.Sample(b"fixture", "text/plain", "fixture")
    url = "https://raw.githubusercontent.com/repo/file?token=secret-fixture"
    with patch.object(sources.HttpSource, "fetch", return_value=sample):
        code, result = invoke(capsys, "source", "nep", "--url", url, "--save")
    record = (Path(result["bundle"]) / "provenance.json").read_text()
    assert code == 0 and "secret-fixture" not in record
    assert json.loads(record)["identifier"] == "/repo/file"


@pytest.mark.parametrize(
    "arguments",
    [
        ("mp", "--file", "file"),
        ("uploads", "--url", "https://fixture.test"),
        ("vasp-potcar", "--file", "POTCAR"),
        ("uploads", "--save"),
        ("mp", "--param", "missing-equals"),
    ],
)
def test_invalid_source_options_fail_before_any_retrieval(capsys, arguments: tuple) -> None:
    with (
        patch.object(sources.HttpSource, "fetch") as fetch,
        patch.object(sources.FolderSource, "read_file") as read_file,
    ):
        invoke_expecting_usage_error(capsys, "source", *arguments)
    fetch.assert_not_called()
    read_file.assert_not_called()


def test_pending_probe_exits_nonzero_with_structured_result(capsys) -> None:
    with patch.object(sources.Source, "probe", return_value={"status": "pending"}):
        code, result = invoke(capsys, "source", "mp")
    assert (code, result["status"]) == (1, "pending")


def test_offline_check_never_probes_sources(capsys, quiet_check) -> None:
    with patch.object(sources.Source, "probe", side_effect=AssertionError("probed sources")):
        code, result = invoke(capsys, "check")
    assert code == 0 and "sources" not in result
    assert (result["local"]["status"], result["scheduler"]["status"]) == ("passed", "pending")


def test_online_check_keeps_each_source_status(capsys, quiet_check) -> None:
    def probe(source: sources.Source) -> dict:
        return {"status": "failed" if source.id == "cod" else "pending"}

    with patch.object(sources.Source, "probe", autospec=True, side_effect=probe):
        _, result = invoke(capsys, "check", "--online")
    assert set(result["sources"]) == set(sources.CATALOG)
    assert result["sources"]["cod"]["status"] == "failed"


def test_failed_local_check_is_a_usage_error_not_a_pass(capsys) -> None:
    failure = checks.LocalCheckFailed("NEP header species were not read")
    with patch.object(checks, "run_local_checks", side_effect=failure):
        assert "NEP header" in invoke_expecting_usage_error(capsys, "check")


def test_model_plan_flags_reach_the_planner(capsys) -> None:
    from materials_kitchen import models

    planned = {"weights_downloaded": False, "inference_performed": False}
    with patch.object(models, "plan", return_value=planned) as plan:
        code, _ = invoke(capsys, "models", "plan", "mace", "--tag", "v1", "--asset", "a", "--save")
    assert code == 0
    assert plan.call_args.kwargs | {"repository": plan.call_args.args[0]} == {
        "repository": "mace",
        "tag": "v1",
        "asset": "a",
        "path": None,
        "ref": "HEAD",
        "save": True,
        "directory": None,
    }


def test_missing_scientific_dependency_points_to_full_extra(capsys) -> None:
    missing = ModuleNotFoundError("No module named 'ase'", name="ase")
    with patch.object(checks, "run_local_checks", side_effect=missing):
        assert "uv sync --all-extras" in invoke_expecting_usage_error(capsys, "check")


def test_missing_internal_module_is_not_reported_as_missing_extra() -> None:
    broken = ModuleNotFoundError("internal", name="materials_kitchen.absent")
    with patch.object(checks, "run_local_checks", side_effect=broken):
        with pytest.raises(ModuleNotFoundError):
            cli.main(["check"])


@pytest.mark.parametrize(
    "arguments",
    [
        ["init"],
        ["task", "new", "cli-fixture"],
        ["models", "repos"],
        ["prepare", "vasp", str(FIXTURES_DIR / "structure.extxyz"), "{storage}/vasp"],
        ["inspect-output", "vasp", str(FIXTURES_DIR / "vasp.out")],
        ["inspect-nep", str(FIXTURES_DIR / "nep.header")],
    ],
)
def test_installed_module_runs_file_commands_without_engines(
    storage_root: Path, arguments: list[str]
) -> None:
    command = [argument.format(storage=storage_root) for argument in arguments]
    result = subprocess.run(
        [sys.executable, "-B", "-m", "materials_kitchen", *command],
        cwd=storage_root,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT_SECONDS,
    )
    assert result.returncode == 0, result.stderr
    assert isinstance(json.loads(result.stdout), dict)
    assert not (storage_root / "vasp" / "POTCAR").exists()


def test_every_command_says_what_it_does_in_the_help() -> None:
    assert list(_unexplained(cli.build_parser(), "mk")) == []


def _unexplained(parser: argparse.ArgumentParser, path: str):
    """Commands under `path` that `--help` lists without a description."""
    for group in parser._subparsers._group_actions if parser._subparsers else []:
        explained = {id(group.choices[action.dest]) for action in group._choices_actions}
        for name, command in group.choices.items():
            if id(command) not in explained:
                yield f"{path} {name}"
            yield from _unexplained(command, f"{path} {name}")


def test_an_error_is_printed_as_json_with_exit_code_2(
    storage_root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        cli.main(["task", "show", "no-such-task"])
    error = json.loads(capsys.readouterr().err)
    assert (stopped.value.code, error["status"], "no-such-task" in error["error"]) == (
        2,
        "error",
        True,
    )
