#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PIP_CACHE_DIR="$PWD/.cache/pip" HF_HOME="$PWD/.cache/hf"
python3 -m venv .venv
python=.venv/bin/python
"$python" -m pip install --upgrade pip
"$python" -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.8.0 torchvision==0.23.0
"$python" -m pip install -r requirements.txt
"$python" model.py
