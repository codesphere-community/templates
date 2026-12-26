#!/bin/sh
set -eu
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
if [ "${MODE:-sample}" = local ]; then
  python3.12 -m venv .translator
  .translator/bin/python -m pip install 'libretranslate==1.11.0'
fi
.venv/bin/python build.py
