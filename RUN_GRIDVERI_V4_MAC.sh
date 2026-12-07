#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs results_v4
exec > >(tee -a logs/v4_launcher.log) 2>&1
if [[ "$(uname -s)" != Darwin ]]; then echo 'macOS launcher only'; exit 1; fi
export PATH="/Library/Frameworks/Python.framework/Versions/3.11/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
if ! mkdir .v4_run_lock 2>/dev/null; then echo 'V4 run lock exists. Check that no V4 process is running before removing .v4_run_lock.'; exit 1; fi
trap 'rmdir .v4_run_lock' EXIT
python3 -c 'import sys; assert sys.version_info >= (3,10), "Python 3.10+ required"'
if [[ ! -x .venv_v4/bin/python ]]; then python3 -m venv .venv_v4; fi
PY=.venv_v4/bin/python
"$PY" -m pip install --only-binary=:all: -r requirements_v4.txt
"$PY" -m unittest discover -s tests_v4 -v
if command -v ollama >/dev/null; then OLLAMA=$(command -v ollama)
elif [[ -x runtime/Ollama.app/Contents/Resources/ollama ]]; then OLLAMA="$PWD/runtime/Ollama.app/Contents/Resources/ollama"
elif [[ -x /Applications/Ollama.app/Contents/Resources/ollama ]]; then OLLAMA=/Applications/Ollama.app/Contents/Resources/ollama
else echo 'Existing Ollama executable not found'; exit 1; fi
export OLLAMA_HOST=127.0.0.1:11434
if ! curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
 "$OLLAMA" serve >logs/v4_ollama.log 2>&1 &
 for i in $(seq 1 45); do if curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1; then break; fi; sleep 2; done
fi
curl -fsS http://127.0.0.1:11434/api/version; echo
for m in qwen3:0.6b qwen3:1.7b; do "$OLLAMA" show "$m" >/dev/null || { echo "Missing installed model: $m"; exit 1; }; done
caffeinate -i "$PY" -u -m gridveri_v4.run --models qwen3:0.6b qwen3:1.7b
