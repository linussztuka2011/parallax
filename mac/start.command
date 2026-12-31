#!/bin/bash
# Double-click in Finder. Sets everything up on the first run, then starts.
cd "$(dirname "$0")" || exit 1
pause() { echo; read -r -p "Press Return to close."; }

ok() { "$1" -c 'import sys,platform; v=sys.version_info[:2]; m=platform.machine(); sys.exit(0 if (3,9)<=v and (m!="x86_64" or v<=(3,12)) else 1)' 2>/dev/null; }
if [ ! -x .venv/bin/python ]; then
  PY=""
  for c in python3.12 python3.11 python3.13 python3.10 python3; do
    if command -v "$c" >/dev/null && ok "$c"; then PY="$c"; break; fi
  done
  if [ -z "$PY" ]; then
    echo "Please install Python 3.12 from https://www.python.org/downloads/ and start again."
    pause; exit 1
  fi
  echo "First start: installing (a few minutes)..."
  "$PY" -m venv .venv || { pause; exit 1; }
fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  .venv/bin/python -m pip install --quiet -r requirements.txt || { echo "Installation failed."; pause; exit 1; }
  cp requirements.txt .venv/installed.txt
fi
.venv/bin/python -m handmouse "$@" || pause
