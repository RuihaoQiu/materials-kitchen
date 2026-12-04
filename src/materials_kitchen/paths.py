"""Filesystem locations shared across the package."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"
FIXTURES_DIR = DATA_DIR / "fixtures"
# The checkout root, as installed in editable mode by `uv sync`; holds .env and default storage.
PROJECT_ROOT = PACKAGE_DIR.parents[1]
