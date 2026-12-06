"""Configured local folders: uploads and licensed or group-managed libraries."""

from typing import Any

from materials_kitchen import compute, config
from materials_kitchen.sources.base import FolderSource


class Uploads(FolderSource):
    def default_location(self) -> str | None:
        return str(config.default_upload_dir())


class VaspPotcar(FolderSource):
    """Licensed POTCARs are presence-checked only: never read or listed."""

    discloses_names = False

    def read_file(self, name: str) -> bytes:
        raise ValueError("licensed VASP files are presence-checked only")

    def check_access(self) -> dict[str, Any]:
        if not config.setting("VASP_PP_PATH") and compute.remote_root():
            return compute.remote_potcar_check()
        result = super().check_access()
        root = self.directory()
        nested = any(
            path.is_file() and path.resolve().is_relative_to(root)
            for path in root.glob("*/POTCAR*")
        )
        if not nested and not (root / "POTCAR").is_file():
            return {
                "status": "pending",
                "evidence": "directory readable; no standard POTCAR layout found",
            }
        return result
