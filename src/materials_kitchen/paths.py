"""Filesystem locations shared across the package."""

from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
DATA_DIR = PACKAGE_DIR / "data"
FIXTURES_DIR = DATA_DIR / "fixtures"
# Assumes the editable source checkout that `uv sync` installs; Phase 3 moves this into config.
PROJECT_ROOT = PACKAGE_DIR.parents[1]
