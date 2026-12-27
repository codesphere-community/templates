#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export HOME="$PWD/.runtime"
export XDG_DATA_HOME="$HOME/share" XDG_CONFIG_HOME="$HOME/config" XDG_CACHE_HOME="$HOME/cache"
export PYTHONUNBUFFERED=1
mkdir -p "$HOME" "$XDG_DATA_HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
case "${1:-}" in
  prepare)
    "${PYTHON:-python3}" -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -c 'from libretranslate.init import check_and_install_models; check_and_install_models(load_only_lang_codes=["en", "es"])'
    ;;
  test|run)
    export PATH="$PWD/.venv/bin:$PATH"
    if [[ "$1" == test ]]; then
      .venv/bin/python -m unittest discover -s tests -v
    fi
    exec .venv/bin/python services.py "$1"
    ;;
  *)
    echo "Usage: bash workspace.sh prepare|test|run" >&2
    exit 2
    ;;
esac
