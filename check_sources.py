"""Bounded source connection checks. No research queries or scientific execution."""

import hashlib
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import kitchen  # noqa: E402
import suppliers  # noqa: E402


def main():
    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "location": "local Windows checkout",
        "scope": "source infrastructure only; no material search, model execution, or scientific workloads",
        "sources": {},
    }
    path = ROOT / ".kitchen/provenance/source-connections.json"

    def save():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    def note(source, result):
        report["sources"][source] = result
        save()
        print(json.dumps({"source": source, **result}), flush=True)

    for source in ("mp", "nomad", "aflow"):
        saved = (
            ROOT
            / ".kitchen/provenance"
            / ({"mp": "mp", "nomad": "nomad", "aflow": "aflow"}[source] + "-access-check.json")
        )
        if saved.exists():
            try:
                previous = json.loads(saved.read_text())
                if not isinstance(previous, dict):
                    raise ValueError("expected a report object")
            except (OSError, ValueError) as exc:
                note(
                    source,
                    {
                        "status": "incomplete",
                        "reason": "previous check unreadable; run kitchen.py source " + source,
                        "error_type": type(exc).__name__,
                    },
                )
            else:
                note(
                    source,
                    {
                        "status": "previously verified; not retested",
                        "evidence": str(saved),
                        "checked_at": previous.get("checked_at"),
                        "limits": previous.get("scope_limits", []),
                    },
                )
        else:
            note(
                source,
                {
                    "status": "not checked",
                    "reason": "no previous check; run kitchen.py source " + source,
                },
            )
    for source in (
        "cod",
        "materials-cloud",
        "mptrj",
        "published",
        "kim",
        "nist",
        "nep",
        "cp2k-data",
    ):
        item = suppliers.CATALOG[source]
        result = {"endpoint": item["probe"], "checked_at": datetime.now(UTC).isoformat()}
        try:
            url = None
            if source == "mptrj":
                url = "https://api.figshare.com/v2/articles/23713842"
            elif source == "nep":
                url = (
                    "https://raw.githubusercontent.com/"
                    + kitchen.PUBLIC_SAMPLES["NEP-README.md"][1]
                )
            elif source == "cp2k-data":
                url = (
                    "https://raw.githubusercontent.com/" + kitchen.PUBLIC_SAMPLES["BASIS_MOLOPT"][1]
                )
            payload, ctype, origin = suppliers.remote(source, url=url)
            bundle = kitchen.save_sample(
                kitchen.storage(),
                source,
                "connection-check:" + (url or item["example"]),
                payload,
                origin,
            )
            result.update(
                {
                    "bundle": str(bundle),
                    "bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "endpoint": url or item["probe"],
                }
            )
            if source == "cod" and importlib.util.find_spec("ase") is None:
                if b"data_" not in payload or b"_cell_length_a" not in payload:
                    raise ValueError("Expected CIF content missing")
                result.update(
                    status="retrieval verified; parser pending",
                    operation="public CIF download",
                    limits=[
                        "ASE parser not installed in API-only environment; semantic structure parsing not tested"
                    ],
                )
            elif source == "mptrj":
                data = json.loads(payload)
                if data.get("id") != 23713842 or not data.get("files"):
                    raise ValueError("MPtrj release metadata did not match")
                result.update(
                    status="metadata verified",
                    operation="dataset release and file manifest",
                    title=data.get("title"),
                    version=data.get("version"),
                    files=[{"name": f.get("name"), "bytes": f.get("size")} for f in data["files"]],
                    limits=["large dataset files not downloaded"],
                )
            else:
                suppliers.validate(source, payload, ctype)
                result["status"] = "verified"
                result["operation"] = {
                    "materials-cloud": "public archive metadata",
                    "published": "DataCite DOI metadata",
                    "kim": "one-model metadata query",
                    "nist": "repository index retrieval",
                    "nep": "pinned model-listing README",
                    "cp2k-data": "pinned basis-set file",
                    "cod": "CIF retrieval and parsing",
                }[source]
                if source in ("nep", "cp2k-data"):
                    filename = "NEP-README.md" if source == "nep" else "BASIS_MOLOPT"
                    if hashlib.sha256(payload).hexdigest() != kitchen.PUBLIC_SAMPLES[filename][2]:
                        raise ValueError("Pinned-file checksum mismatch")
                    result["pinned_checksum_verified"] = True
                if source == "cp2k-data":
                    pp_url = (
                        "https://raw.githubusercontent.com/"
                        + kitchen.PUBLIC_SAMPLES["GTH_POTENTIALS"][1]
                    )
                    pp, pp_type, pp_origin = suppliers.remote("cp2k-data", url=pp_url)
                    if (
                        hashlib.sha256(pp).hexdigest()
                        != kitchen.PUBLIC_SAMPLES["GTH_POTENTIALS"][2]
                    ):
                        raise ValueError("Pinned pseudopotential checksum mismatch")
                    pp_bundle = kitchen.save_sample(
                        kitchen.storage(), "cp2k-data", "pinned:GTH_POTENTIALS", pp, pp_origin
                    )
                    result["pseudopotentials"] = {
                        "status": "verified",
                        "bundle": str(pp_bundle),
                        "bytes": len(pp),
                        "sha256": hashlib.sha256(pp).hexdigest(),
                    }
                    result["operation"] = "pinned basis-set and pseudopotential files"
                if source == "kim":
                    data = json.loads(payload)
                    result["metadata_example"] = (
                        data[0] if isinstance(data, list) else list(data)[:3]
                    )
                if source in ("kim", "nist", "nep"):
                    result["limits"] = [
                        "model artifact downloads and engine compatibility untested; no models executed"
                    ]
            note(source, result)
        except Exception as exc:
            # Supplier errors omit credentials and request headers.
            result.update(
                status="incomplete",
                error=str(exc)
                if isinstance(exc, (ValueError, ImportError))
                else type(exc).__name__,
            )
            note(source, result)
    try:
        index_url = "https://aflow.org/prototype-encyclopedia/"
        index_payload, index_type, index_host = suppliers.remote("aflow", url=index_url)
        if b"prototype" not in index_payload.lower():
            raise ValueError("Prototype index marker missing")
        index_bundle = kitchen.save_sample(
            kitchen.storage(), "aflow", "prototype-encyclopedia-index", index_payload, index_host
        )
        note(
            "aflow-prototypes",
            {
                "status": "verified index retrieval",
                "endpoint": index_url,
                "bundle": str(index_bundle),
                "bytes": len(index_payload),
                "sha256": hashlib.sha256(index_payload).hexdigest(),
                "limits": ["individual prototype definitions untested"],
            },
        )
    except (ValueError, OSError) as exc:
        note("aflow-prototypes", {"status": "incomplete", "error": str(exc)})
    for source in ("icsd", "vasp-potcar", "group", "local-reference", "uploads"):
        note(source, kitchen.probe(source))
    note(
        "cp2k-compute-library",
        {
            "status": "pending",
            "reason": "remote compute and CP2K_DATA_DIR not configured; public file checks are separate",
        },
    )
    print("REPORT=" + str(path), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
