"""CP2K input libraries: basis sets, plus a check that pseudopotentials are reachable."""

import hashlib
from typing import Any

from materials_kitchen.sources.base import MarkerSource

POTENTIALS_URL = "https://raw.githubusercontent.com/cp2k/cp2k/master/data/GTH_POTENTIALS"
POTENTIALS_MARKER = b"GTH-PBE"


class Cp2kData(MarkerSource):
    marker = b"dzvp"
    rejects_html = True

    def check_access(self) -> dict[str, Any]:
        result = super().check_access()
        try:
            potentials = self.fetch(url=POTENTIALS_URL).payload
            if POTENTIALS_MARKER not in potentials:
                raise ValueError("expected GTH-PBE entries")
        except (ValueError, OSError) as exc:
            result["status"] = "partial"
            result["evidence"] += f"; potential check: {exc}"
            return result
        result["evidence"] += "; upstream GTH_POTENTIALS also checked"
        result["potential_sha256"] = hashlib.sha256(potentials).hexdigest()
        return result
