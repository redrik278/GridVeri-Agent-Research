#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv_v5/bin/python || ! -f results_v7/cohort.json ]]; then
 echo 'Run from your existing completed ~/GridVeri-Agent-macOS project.' >&2; exit 1
fi
export PYTHONPATH="$PWD/review_dependencies${PYTHONPATH:+:$PYTHONPATH}"
.venv_v5/bin/python -m gridveri_studio.server "$@"
