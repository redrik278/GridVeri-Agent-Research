#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
if [[ ! -x .venv_v5/bin/python || ! -f results_v51/cohort.json || ! -f results_v51/run_config.json ]]; then
  echo 'Existing V5.1 environment and completed results are required. Run inside ~/GridVeri-Agent-macOS.' >&2
  exit 1
fi
if ! mkdir .v6_run_lock 2>/dev/null; then
  echo 'V6 lock exists. Ensure no V6 process is running before removing .v6_run_lock.' >&2; exit 1
fi
trap 'rmdir .v6_run_lock 2>/dev/null || true' EXIT
mkdir -p logs
exec > >(tee -a logs/v6_launcher.log) 2>&1
export PYTHONPATH="$ROOT/review_dependencies${PYTHONPATH:+:$PYTHONPATH}"
PY=.venv_v5/bin/python
if ! "$PY" -c 'import xlrd' 2>/dev/null; then
  "$PY" -m pip install --target review_dependencies --only-binary=:all: xlrd==2.0.2
fi
"$PY" -c 'import xlrd,pandas,sklearn;print("Dependencies ready")'
"$PY" -m unittest discover -s tests_v6 -v
"$PY" -m gridveri_v6.campaign
