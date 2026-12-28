#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ ! -e .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -q -r requirements.txt
if [ ! -f frontend/dist/index.html ]; then
  (cd frontend && npm ci && npm run build)
fi
echo "Open http://127.0.0.1:8000 in your browser"
exec .venv/bin/python -m uvicorn verdict.api:app
