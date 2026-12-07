#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
exec > >(tee -a logs/v2_launcher.log) 2>&1
if [[ "$(uname -s)" != Darwin ]]; then echo 'macOS launcher only'; exit 1; fi
export PATH="/Library/Frameworks/Python.framework/Versions/3.11/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
if [[ ! -x .venv_v2/bin/python ]]; then python3 -m venv .venv_v2; fi
PY=.venv_v2/bin/python
"$PY" -m pip install --only-binary=:all: -r requirements_v2.txt
"$PY" -m unittest discover -s tests_v2 -v
if [[ -d .v2_run_lock ]]; then echo 'V2 run lock exists. Ensure no V2 process is running before removing .v2_run_lock.'; exit 1; fi
mkdir .v2_run_lock
trap 'rmdir .v2_run_lock' EXIT
if command -v ollama >/dev/null; then OLLAMA=$(command -v ollama)
elif [[ -x runtime/Ollama.app/Contents/Resources/ollama ]]; then OLLAMA="$PWD/runtime/Ollama.app/Contents/Resources/ollama"
elif [[ -x /Applications/Ollama.app/Contents/Resources/ollama ]]; then OLLAMA=/Applications/Ollama.app/Contents/Resources/ollama
else echo 'Existing Ollama executable not found. Restore your V1 installation.'; exit 1; fi
export OLLAMA_HOST=127.0.0.1:11434
if ! curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  "$OLLAMA" serve >logs/v2_ollama.log 2>&1 &
  for i in $(seq 1 45); do if curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then break; fi; sleep 2; done
fi
curl -fsS http://127.0.0.1:11434/api/version; echo
for m in qwen3:0.6b qwen3:1.7b; do "$OLLAMA" show "$m" >/dev/null || { echo "Missing installed model: $m"; exit 1; }; done
caffeinate -i "$PY" -u -m gridveri_v2.run --models qwen3:0.6b qwen3:1.7b
