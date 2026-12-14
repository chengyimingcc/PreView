#!/usr/bin/env sh
set -eu
cd "$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BID_RUN_PYTHON="${BID_PYTHON:-.venv/bin/python}"
if [ ! -x "$BID_RUN_PYTHON" ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
exec "$BID_RUN_PYTHON" -m uvicorn app:app --host 127.0.0.1 --port "${BID_PORT:-8765}" --no-access-log
