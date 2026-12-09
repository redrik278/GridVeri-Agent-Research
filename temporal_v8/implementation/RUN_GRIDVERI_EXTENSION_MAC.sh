#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
PY="$HOME/GridVeri-Agent-macOS/.venv_v5/bin/python"
[[ -x "$PY" ]] || { echo "Existing GridVeri Python environment missing: $PY"; exit 1; }
export PYTHONDONTWRITEBYTECODE=1
export PYTHONUNBUFFERED=1
export PYTHONPATH="$HOME/GridVeri-Agent-macOS/review_dependencies${PYTHONPATH:+:$PYTHONPATH}"
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
mkdir -p logs
if ! curl -fsS --connect-timeout 2 http://127.0.0.1:11434/api/tags >/dev/null; then
  open -a Ollama
  for i in $(seq 1 30); do curl -fsS --connect-timeout 2 http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break; sleep 2; done
fi
"$PY" -c 'import numpy,pandas,scipy,sklearn,lxml,xlrd; print("Existing research dependencies verified")'
echo "SOFTWARE TESTS ONLY (not scientific inference)"
"$PY" -m unittest discover -s tests -q
echo "REAL DATA ACQUISITION AND EVALUATION"
"$PY" extension_2025.py 2>&1 | tee -a logs/extension.log
open -R "$PWD/UPLOAD_GRIDVERI_EXTENSION_RESULTS.zip"
open "$PWD/run/AUTHOR_REVIEW.html"
