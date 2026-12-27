#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PIP_CACHE_DIR="$PWD/.cache/pip"
python3 -m venv .venv
py=.venv/bin/python
"$py" -m pip install --upgrade pip
if [[ $(uname -s) == Linux ]]; then
  "$py" -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0
fi
"$py" -m pip install -r requirements.txt
"$py" prepare.py
