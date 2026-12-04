"""Small public input files pinned by commit and SHA-256, cached under raw/pinned/."""

import hashlib
from pathlib import Path
from typing import NamedTuple

from materials_kitchen import sources, storage

RAW_GITHUB = "https://raw.githubusercontent.com/"
CP2K_REVISION = "cp2k/cp2k/3d5d2e53f790f2bb141e53f5828b042784dd6017/data/"
GPUMD_REVISION = "brucefan1983/GPUMD/d119af1a86b070e42aed65edbe5e795d3f62332b/"


class PinnedFile(NamedTuple):
    source: str
    path: str
    sha256: str

    @property
    def url(self) -> str:
        return RAW_GITHUB + self.path


PINNED_FILES = {
    "BASIS_MOLOPT": PinnedFile(
        "cp2k-data",
        CP2K_REVISION + "BASIS_MOLOPT",
        "686dd72e7601ee41d4a173e4c7c3946f1e750f03095090f44d3821c180a81a61",
    ),
    "GTH_POTENTIALS": PinnedFile(
        "cp2k-data",
        CP2K_REVISION + "GTH_POTENTIALS",
        "5a9bfbc3b37a55917ade4fb704b80546d210d843759b94e3915e74acfc3fafb2",
    ),
    "NEP-README.md": PinnedFile(
        "nep",
        GPUMD_REVISION + "potentials/nep/readme.md",
        "cbcd74274088d63a00541d192fefc0803f592f2d713b45862a9c0c56b2ef7726",
    ),
}


def fetch_pinned_files() -> dict[str, str]:
    """Download (or reuse) each pinned file, refusing any checksum mismatch."""
    root = storage.ensure_layout()
    return {name: str(_ensure_pinned(root, name, pinned)) for name, pinned in PINNED_FILES.items()}


def _ensure_pinned(root: Path, name: str, pinned: PinnedFile) -> Path:
    target = root / "raw" / "pinned" / pinned.sha256 / name
    cached = target.exists()
    payload = (
        target.read_bytes() if cached else sources.get(pinned.source).fetch(url=pinned.url).payload
    )
    if hashlib.sha256(payload).hexdigest() != pinned.sha256:
        raise ValueError(f"checksum mismatch for {name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not cached:
        with target.open("xb") as stream:
            stream.write(payload)
    record = target.parent / "provenance.json"
    if not record.exists():
        storage.write_json(
            record,
            {
                "source": pinned.source,
                "url": pinned.url,
                "sha256": pinned.sha256,
                "bytes": len(payload),
                "recorded_at": storage.utc_now(),
            },
        )
    return target
