#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs results_v51
exec > >(tee -a logs/v51_launcher.log) 2>&1
export PATH="/Library/Frameworks/Python.framework/Versions/3.11/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
if [[ "$(uname -s)" != Darwin ]]; then echo 'macOS launcher only'; exit 1; fi
if ! mkdir .v51_run_lock 2>/dev/null; then echo 'V5 lock exists. Check that no V5 process is running before removing .v51_run_lock.'; exit 1; fi
trap 'rmdir .v51_run_lock' EXIT
if [[ -d .v5_run_lock ]]; then echo "Original V5 lock exists; confirm original run is stopped before removing stale lock."; exit 1; fi
python3 -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
if [[ ! -x .venv_v5/bin/python ]]; then python3 -m venv .venv_v5; fi
PY=.venv_v5/bin/python
"$PY" -m pip install --only-binary=:all: -r requirements_v5.txt
"$PY" -m unittest discover -s tests_v51 -v
# Do not start Ollama until benchmark adequacy has been established.
"$PY" -u -m gridveri_v51.run --prepare-only
if command -v ollama >/dev/null; then OLLAMA=$(command -v ollama)
elif [[ -x runtime/Ollama.app/Contents/Resources/ollama ]]; then OLLAMA="$PWD/runtime/Ollama.app/Contents/Resources/ollama"
elif [[ -x /Applications/Ollama.app/Contents/Resources/ollama ]]; then OLLAMA=/Applications/Ollama.app/Contents/Resources/ollama
else echo 'Existing Ollama executable not found'; exit 1; fi
export OLLAMA_HOST=127.0.0.1:11434
if ! curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
 "$OLLAMA" serve >logs/v51_ollama.log 2>&1 &
 for i in $(seq 1 45); do if curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then break; fi; sleep 2; done
fi
curl -fsS http://127.0.0.1:11434/api/version; echo
MODELS=(qwen3:0.6b qwen3:1.7b)
# Explicit opt-in only; no multi-GB model downloads without user request.

for m in "${MODELS[@]}"; do "$OLLAMA" show "$m" >/dev/null || { echo "Missing installed model: $m"; exit 1; }; done
"$PY" -u -m gridveri_v51.run --models "${MODELS[@]}"
