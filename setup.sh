#!/usr/bin/env bash
set -euo pipefail

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -e .

python -m pytest

echo "Ready. Optional browser backend:"
echo "  pip install -e '.[browser]' && playwright install chromium"
