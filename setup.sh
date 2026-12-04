#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
"${MATERIALS_SETUP_PYTHON:-python3}" setup_environment.py --check
