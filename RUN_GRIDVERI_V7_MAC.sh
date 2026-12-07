#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
if [[ ! -x .venv_v5/bin/python || ! -f results_v6/cohort.json || ! -f results_v51/cohort.json || ! -f results_v6/config.json || ! -f gridveri_v6/campaign.py ]]; then
  echo 'Existing completed V5.1 and V6 project required. Run in ~/GridVeri-Agent-macOS.' >&2
  exit 1
fi
if ! mkdir .v7_run_lock 2>/dev/null; then
  echo 'V7 lock exists. Check whether the V7 process is running before removing .v7_run_lock.' >&2; exit 1
fi
trap 'rmdir .v7_run_lock 2>/dev/null || true' EXIT
mkdir -p logs
exec > >(tee -a logs/v7_launcher.log) 2>&1
export PYTHONPATH="$ROOT/review_dependencies${PYTHONPATH:+:$PYTHONPATH}"
PY=.venv_v5/bin/python
"$PY" -c 'import xlrd,pandas,sklearn,lxml,scipy;print("Existing dependencies ready")'
"$PY" -m unittest discover -s tests_v6 -v
"$PY" -m unittest discover -s tests_v7 -v
# Use API to check Ollama and only pull the larger model if absent.
if ! "$PY" -c 'from gridveri_v6.legacy.ollama import api; print(api("/api/version"))'; then
  echo 'Start Ollama and rerun this command.' >&2; exit 1
fi
if ! "$PY" -c 'from gridveri_v6.legacy.ollama import api; import sys; sys.exit(0 if any(x["name"]=="qwen3:4b" for x in api("/api/tags")["models"]) else 1)'; then
  echo 'Downloading Qwen3 4B once (approximately 2.5 GB). Existing models will be preserved.'
  ollama pull qwen3:4b
fi
"$PY" -m gridveri_v7.campaign
