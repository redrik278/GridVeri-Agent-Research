# GridVeri-Agent — public research snapshot

Author: Md. Redwan Ahmed. Retrospective research software, not operational grid monitoring or causal fault diagnosis.

This release is derived from the frozen private commit `aca0361d4e5feb485c068846a3c3fa315c76183e`. It retains original implementation files (V1–V7 and Research Studio), archived aggregate metrics, source/configuration manifests, and a reduced classification ledger for V5.1/V6/V7. No raw source narrative, model output text, complete case evidence, original review exports, credentials, or private Git history is intended to be included. Some archived aggregate metrics include derived error statistics. The software can be inspected, and classification accuracy recomputed without an LLM. The public snapshot is not a complete offline reproduction of inference.

## Main findings

The three main test cohorts contain 96, 80 and 32 contexts, respectively. V7 hybrid balanced accuracy was 84.375% (27/32), identical to its conventional baseline at zero agent weight. Standalone and selective agents reached 31.25% balanced accuracy with zero non-weather recall. The calibration coverage gate failed. No operational superiority or incident-specific attribution is established. The 25,536 cumulative method-case slots across versions are not independent incidents.

## Verify without new experiments

`python3 verify_public.py` verifies file hashes, ledger counts, and test balanced accuracy from the released prediction labels. It does not run any LLM or recreate data acquisition.

## Run the original implementation

Use Python 3.11 and `requirements-studio.txt`. The preserved campaign scripts acquire upstream files and require their original input layouts. The Studio needs authorized copies of the frozen cohort, trials, test/calibration case outputs, calibration gate and configurations from the private research archive. Some original tests require those files. Obtain those through the author subject to source terms; do not assume the public checkout alone will run Studio replay. Restore data in a separate working copy, not this immutable release, and follow `README_GRIDVERI_STUDIO.md` if present. Model inference requires local Ollama and the pinned model versions. New runs are not part of the frozen experiment.

## Evidence availability

The complete private archive is preserved separately. Access to detailed evidence for verification is subject to applicable source terms and author arrangements. See `DATA_RIGHTS.md` for source citations and exclusions. No full independent reproduction has been claimed for the reduced public snapshot. The original experiment files are unchanged.
