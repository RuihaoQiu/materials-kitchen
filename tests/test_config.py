"""Settings resolution: environment first, then the checkout's .env; same paths on every OS."""

import json
import os
from pathlib import Path

from materials_kitchen import cli, config, sources


def test_uploads_default_to_storage_root_on_every_platform(isolated_settings: Path) -> None:
    uploads = isolated_settings / ".kitchen" / "uploads"
    uploads.mkdir(parents=True)
    assert sources.get("uploads").directory() == uploads.resolve()


def test_uploads_follow_configured_storage_root(isolated_settings: Path, tmp_path_factory) -> None:
    storage = tmp_path_factory.mktemp("storage")
    (storage / "uploads").mkdir()
    os.environ["MATERIALS_STORAGE_ROOT"] = str(storage)
    assert sources.get("uploads").directory() == (storage / "uploads").resolve()


def test_any_setting_falls_back_to_env_file_without_entering_environment(
    isolated_settings: Path,
) -> None:
    (isolated_settings / ".env").write_text(
        'MATERIALS_STORAGE_ROOT="/data/with space"\n', encoding="utf-8"
    )
    assert config.storage_root() == Path("/data/with space")
    assert "MATERIALS_STORAGE_ROOT" not in os.environ


def test_environment_overrides_env_file(isolated_settings: Path) -> None:
    (isolated_settings / ".env").write_text("MATERIALS_COMPUTE_SSH=file-host\n", encoding="utf-8")
    os.environ["MATERIALS_COMPUTE_SSH"] = "environment-host"
    assert config.setting("MATERIALS_COMPUTE_SSH") == "environment-host"


def test_settings_command_says_where_each_setting_is_set_never_its_value(
    isolated_settings: Path, capsys
) -> None:
    (isolated_settings / ".env.example").write_text("MP_API_KEY=\n# MATERIALS_REMOTE_ROOT=\n")
    (isolated_settings / ".env").write_text("MP_API_KEY=secret-value\n")
    assert cli.main(["settings"]) == 0
    printed = capsys.readouterr().out
    assert json.loads(printed)["settings"] == {"MP_API_KEY": ".env", "MATERIALS_REMOTE_ROOT": None}
    assert "secret-value" not in printed
