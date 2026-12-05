#!/usr/bin/env bash
# One-command local setup (macOS / Linux / WSL / Git Bash).
#   ./scripts/setup.sh            # venv + Python deps + .env + UI build + doctor
#   ./scripts/setup.sh --no-ui    # skip the npm build (ui/dist is committed)
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || PY=python
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' \
  || { echo "Python 3.11+ is required (found: $("$PY" --version 2>&1))."; exit 1; }

if [ ! -d .venv ]; then
  echo "==> Creating .venv"
  "$PY" -m venv .venv
fi
if [ -x .venv/bin/python ]; then VENV_PY=.venv/bin/python; else VENV_PY=.venv/Scripts/python.exe; fi

echo "==> Installing Python dependencies"
"$VENV_PY" -m pip install --quiet --upgrade pip
"$VENV_PY" -m pip install --quiet -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "==> Created .env from .env.example. Add at least one free AI key to it."
fi

if [ "${1:-}" != "--no-ui" ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "==> Building the web UI"
    npm --prefix ui ci --silent
    npm --prefix ui run build --silent
  else
    echo "==> npm not found: using the committed ui/dist build."
  fi
fi

echo
"$VENV_PY" -m content_machine doctor || true
echo
echo "Start the app:  $VENV_PY -m content_machine serve   (then open http://127.0.0.1:8080)"
