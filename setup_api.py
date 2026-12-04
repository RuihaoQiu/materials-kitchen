"""Prepare only the HTTP client for kitchen.py, using hashes from uv.lock."""

import json
import pathlib
import subprocess
import sys
import tomllib
import venv

root = pathlib.Path(__file__).resolve().parent
runtime = root / ".kitchen" / "api-env"
packages = {
    p["name"]: p for p in tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))["package"]
}
selected = set()
queue = ["requests"]
while queue:
    name = queue.pop()
    if name in selected:
        continue
    item = packages[name]
    if item.get("source", {}).get("registry") != "https://pypi.org/simple":
        raise RuntimeError("Expected PyPI dependency")
    selected.add(name)
    queue.extend(dep["name"] for dep in item.get("dependencies", []))
if selected != {"requests", "certifi", "charset-normalizer", "idna", "urllib3"}:
    raise RuntimeError("Review unexpected HTTP dependency changes")
venv.EnvBuilder(with_pip=True).create(runtime)
lock = runtime / "requirements.lock"
lines = ["# API-only subset derived from ../uv.lock; no scientific packages"]
for name in sorted(selected):
    item = packages[name]
    artifacts = item.get("wheels", []) + ([item["sdist"]] if "sdist" in item else [])
    hashes = sorted({artifact["hash"] for artifact in artifacts})
    if not hashes:
        raise RuntimeError("Missing artifact hashes")
    lines.append(name + "==" + item["version"] + " " + " ".join("--hash=" + h for h in hashes))
lock.write_text("\n".join(lines) + "\n", encoding="utf-8")
python = runtime / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
subprocess.run(
    [
        str(python),
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "--require-hashes",
        "--index-url",
        "https://pypi.org/simple",
        "-r",
        str(lock),
    ],
    check=True,
)
installed = subprocess.check_output([str(python), "-m", "pip", "freeze"], text=True)
(runtime / "installed.txt").write_text(installed, encoding="utf-8")
print(
    json.dumps({"python": str(python), "dependencies": sorted(selected), "scope": "HTTP API only"})
)
