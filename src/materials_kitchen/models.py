"""Read-only model discovery and user-selected download plans. No weight requests."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import PurePosixPath
from urllib.parse import quote

import requests

from materials_kitchen import config
from materials_kitchen.paths import DATA_DIR

HTTP_FORBIDDEN = 403
HTTP_TOO_MANY_REQUESTS = 429

REPOSITORIES = json.loads((DATA_DIR / "model_repositories.json").read_text(encoding="utf-8"))
MAX_BYTES = 2 * 1024 * 1024


def now():
    return datetime.now(UTC).isoformat()


def clean_path(path):
    if not path:
        return ""
    if (
        path.startswith("/")
        or "\\" in path
        or any(part in {"", ".", ".."} for part in path.split("/"))
    ):
        raise ValueError("Use a relative repository path without traversal")
    return path


def get_json(provider, suffix="", params=None):
    """Only allow repository metadata routes, never contents, blobs or asset downloads."""
    repo = REPOSITORIES[provider]["repository"]
    route_patterns = (
        r"",
        r"/releases",
        r"/releases/tags/[^/]+",
        r"/commits/[^/]+",
        r"/git/trees/[0-9a-f]{40}",
    )
    if not any(re.fullmatch(pattern, suffix) for pattern in route_patterns):
        raise ValueError(
            "Only repository, release, commit and nonrecursive tree metadata routes are allowed"
        )
    url = "https://api.github.com/repos/" + repo + suffix
    immutable = suffix.startswith("/git/trees/") or bool(
        re.fullmatch(r"/commits/[0-9a-f]{40}", suffix)
    )
    cache = config.storage_root() / "cache/model-repositories"
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    target = cache / (key + ".json")
    if immutable and target.exists():
        saved = json.loads(target.read_text(encoding="utf-8"))
        raw = json.dumps(saved["data"], sort_keys=True, separators=(",", ":")).encode()
        if hashlib.sha256(raw).hexdigest() != saved["data_sha256"]:
            raise ValueError("Cached metadata checksum mismatch")
        return saved["data"], saved["evidence"]
    try:
        with requests.Session() as session:
            response = session.get(
                url,
                params=params,
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "materials-kitchen-model-discovery/0.1",
                },
                timeout=(8, 15),
                stream=True,
                allow_redirects=False,
            )
            with response:
                if response.status_code != 200:
                    limited = response.status_code == HTTP_TOO_MANY_REQUESTS or (
                        response.status_code == HTTP_FORBIDDEN
                        and response.headers.get("X-RateLimit-Remaining") == "0"
                    )
                    if limited:
                        raise ValueError(
                            "GitHub is rate-limiting unauthenticated metadata requests"
                            f" (HTTP {response.status_code}); retry later"
                        )
                    raise ValueError("GitHub metadata returned HTTP " + str(response.status_code))
                if int(response.headers.get("Content-Length", "0")) > MAX_BYTES:
                    raise ValueError("Metadata exceeds 2 MiB cap")
                payload = bytearray()
                for chunk in response.iter_content(16384):
                    payload.extend(chunk)
                    if len(payload) > MAX_BYTES:
                        raise ValueError("Metadata exceeds 2 MiB cap")
                data = json.loads(payload)
                evidence = {
                    "url": response.url,
                    "checked_at": now(),
                    "bytes": len(payload),
                    "response_sha256": hashlib.sha256(payload).hexdigest(),
                    "etag": response.headers.get("ETag"),
                    "metadata_only": True,
                }
    except requests.RequestException as exc:
        raise ValueError(type(exc).__name__ + " while fetching GitHub metadata") from None
    raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    target.write_text(
        json.dumps(
            {"data": data, "data_sha256": hashlib.sha256(raw).hexdigest(), "evidence": evidence},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return data, evidence


def repository_info(provider):
    data, evidence = get_json(provider)
    if data.get("full_name", "").lower() != REPOSITORIES[provider]["repository"].lower():
        raise ValueError("Repository identity changed; review configuration")
    license_data = data.get("license") or {}
    return {
        "provider": provider,
        **REPOSITORIES[provider],
        "default_branch": data.get("default_branch"),
        "repository_license": license_data.get("spdx_id"),
        "checkpoint_license": "not established by repository license",
        "evidence": evidence,
    }


def assets(release):
    return [
        {
            "name": a["name"],
            "asset_id": a["id"],
            "size_bytes": a["size"],
            "download_url": a["browser_download_url"],
            "upstream_digest": a.get("digest"),
            "content_type": a.get("content_type"),
            "state": "listed; not downloaded",
        }
        for a in release.get("assets", [])
    ]


def release_record(release):
    return {
        "tag": release["tag_name"],
        "name": release.get("name"),
        "release_id": release["id"],
        "published_at": release.get("published_at"),
        "prerelease": release.get("prerelease", False),
        "model_card_or_release_notes": release["html_url"],
        "assets": assets(release),
    }


def tree_directory(provider, path="", ref="HEAD"):
    """Traverse nonrecursive Git trees; no file contents or LFS objects are requested."""
    clean_path(path)
    if not ref or len(ref) > 160:
        raise ValueError("Invalid Git revision")
    commit, evidence = get_json(provider, "/commits/" + quote(ref, safe=""))
    revision = commit["sha"]
    tree_sha = commit["commit"]["tree"]["sha"]
    combined = clean_path(REPOSITORIES[provider].get("base_path", ""))
    combined = "/".join(part for part in (combined, path) if part)
    if len(combined.split("/")) > 12:
        raise ValueError("Directory nesting exceeds discovery limit")
    for part in combined.split("/") if combined else []:
        data, _ = get_json(provider, "/git/trees/" + tree_sha)
        if data.get("truncated"):
            raise ValueError("Truncated directory metadata; browse a narrower source")
        entry = next((item for item in data["tree"] if item["path"] == part), None)
        if not entry or entry["type"] != "tree":
            raise ValueError("Select a listed directory; file contents are not fetched")
        tree_sha = entry["sha"]
    data, _ = get_json(provider, "/git/trees/" + tree_sha)
    if data.get("truncated"):
        raise ValueError("Truncated tree metadata")
    return data["tree"], revision, combined, evidence


def browse(provider, *, page=1, limit=5, path="", ref="HEAD"):
    if provider not in REPOSITORIES or not 1 <= page <= 100 or not 1 <= limit <= 20:
        raise ValueError("Unknown provider or page/limit outside bounds")
    info = REPOSITORIES[provider]
    result = {
        "provider": provider,
        "repository": info["repository"],
        "documentation": info["documentation"],
        "page": page,
        "limit": limit,
        "weights_downloaded": False,
        "inference_performed": False,
        "review_required": [
            "checkpoint license",
            "supported elements and training domain",
            "output properties and units",
            "task/modality",
            "runtime requirements",
        ],
    }
    if info["discovery"] == "releases":
        if path or ref != "HEAD":
            raise ValueError("Release repositories use pages and tags, not directory paths or refs")
        data, evidence = get_json(provider, "/releases", {"per_page": limit, "page": page})
        if not isinstance(data, list):
            raise ValueError("Expected release metadata list")
        result.update(
            {
                "kind": "releases",
                "entries": [release_record(r) for r in data],
                "next_page": page + 1 if len(data) == limit else None,
                "evidence": evidence,
            }
        )
    else:
        entries, revision, combined, evidence = tree_directory(provider, path, ref)
        entries = sorted(entries, key=lambda item: (item["type"] != "tree", item["path"].lower()))
        selected = entries[(page - 1) * limit : page * limit]
        result.update(
            {
                "kind": "directory",
                "revision": revision,
                "path": path,
                "repository_path": combined,
                "entries": [
                    {
                        "name": e["path"],
                        "kind": "directory" if e["type"] == "tree" else e["type"],
                        "git_sha": e["sha"],
                        "git_blob_size_bytes": e.get("size"),
                        "relative_path": "/".join(p for p in (path, e["path"]) if p),
                        "url": "https://github.com/"
                        + info["repository"]
                        + "/tree/"
                        + revision
                        + "/"
                        + quote(combined + "/" + e["path"], safe="/"),
                    }
                    for e in selected
                ],
                "total_directory_entries": len(entries),
                "next_page": page + 1 if page * limit < len(entries) else None,
                "evidence": evidence,
                "size_note": "Git blob sizes may describe LFS pointer files, not checkpoint download sizes.",
            }
        )
    return result


def plan(provider, *, tag=None, asset=None, path=None, ref="HEAD", save=False, directory=None):
    if provider not in REPOSITORIES:
        raise ValueError("Unknown model repository")
    info = REPOSITORIES[provider]
    result = {
        "provider": provider,
        "repository": info["repository"],
        "documentation": info["documentation"],
        "created_at": now(),
        "status": "selected; not downloaded or runtime-verified",
        "weights_downloaded": False,
        "inference_performed": False,
        "checkpoint_license": None,
        "supported_elements": None,
        "training_domain": None,
        "reference_method_or_task": None,
        "outputs_and_units": None,
        "runtime": None,
        "artifact_sha256_verified": False,
    }
    if info["discovery"] == "releases":
        if not tag or not asset or path or ref != "HEAD":
            raise ValueError("Select an exact --tag and --asset from a release listing")
        release, evidence = get_json(provider, "/releases/tags/" + quote(tag, safe=""))
        match = next((item for item in assets(release) if item["name"] == asset), None)
        if not match:
            raise ValueError("Asset not found in the selected release")
        result.update(
            {
                "release": release_record(release) | {"assets": []},
                "artifact": match,
                "evidence": evidence,
            }
        )
    else:
        if not path or tag or asset:
            raise ValueError("Select a listed --path, optionally with a pinned --ref")
        clean_path(path)
        parent = PurePosixPath(path).parent.as_posix()
        entries, revision, combined, evidence = tree_directory(
            provider, "" if parent == "." else parent, ref
        )
        entry = next((item for item in entries if item["path"] == PurePosixPath(path).name), None)
        if not entry or entry["type"] != "blob" or entry.get("mode") not in {"100644", "100755"}:
            raise ValueError("Select a regular listed file, not a directory or symlink")
        full_path = "/".join(part for part in (combined, entry["path"]) if part)
        result.update(
            {
                "revision": revision,
                "artifact": {
                    "name": entry["path"],
                    "repository_path": full_path,
                    "git_blob_sha": entry["sha"],
                    "git_blob_size_bytes": entry.get("size"),
                    "download_url": "https://raw.githubusercontent.com/"
                    + info["repository"]
                    + "/"
                    + revision
                    + "/"
                    + quote(full_path, safe="/"),
                    "size_note": "Actual artifact size and LFS storage must be checked before download.",
                },
                "evidence": evidence,
            }
        )
    if save:
        directory = directory or config.storage_root() / "models/plans"
        directory.mkdir(parents=True, exist_ok=True)
        import tempfile

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".json",
            prefix=provider + "-",
            dir=directory,
            delete=False,
        ) as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
            result["plan_file"] = stream.name
    return result
