# GridVeri Research Studio (V7)

A local, case-based interface for the completed GridVeri V7 research project. This is a retrospective research demonstration, **not a live power-system monitoring or control system**.

## Run on macOS

Download `GridVeri_Research_Studio.zip` into Downloads. In Terminal:

```bash
cd "$HOME/GridVeri-Agent-macOS" && \
unzip -o "$HOME/Downloads/GridVeri_Research_Studio.zip" && \
caffeinate -i bash RUN_GRIDVERI_STUDIO_MAC.sh
```

The browser opens at http://127.0.0.1:53075/. If the port is busy, run `caffeinate -i bash RUN_GRIDVERI_STUDIO_MAC.sh --port 53076`. Press Ctrl+C in Terminal to stop the local server. Start Ollama first for new inference; refresh the browser after starting Ollama. No command-line `ollama` binary is required. Existing `.venv_v5` and `review_dependencies` are reused; no additional package or model installation is required provided your completed V7 installation remains intact.

## Workflow
1. Search the 128 prepared cases by date, state or case ID; select a case. Inspect the frozen NOAA, EAGLE-I, EIA-930 and matched NRC evidence. NRC matching produced zero records for this cohort; absence of evidence does not establish a non-weather cause.
2. Replay archived results for the 80 calibration/test cases (no inference), or Run live agent to execute the real V7 functions on a selected historical case. The 48 development cases do not have archived V7 inference. Live mode verifies both pinned model digests and uses the exact proposal/critic/retrieval/revision functions with one bounded revision and the original contextual verification. Models are unloaded between calls to reduce RAM usage. New inference can be slow on an Intel Mac, and interrupting the server ends unfinished investigations. Only one live job per server is accepted; do not run the research campaign simultaneously.
3. Inspect observed execution events, cited records, raw proposal, verified agent, conventional baseline, hybrid, selective abstention and numeric peaks. Agent activity is a structured record of system actions, not hidden reasoning. P(weather) is a classifier score, not a probability of causal attribution. The V7 frozen fusion weight is zero, and the coverage gate failed; these are displayed rather than hidden.
4. Ask one of six grounded follow-up questions about a completed report. Answers are deterministic summaries of report facts, not unrestricted LLM chat. Arbitrary date/location questions are not supported; the case explorer searches only the frozen historical cohort.
5. Research analytics displays the ten archived V7 test method metrics. Saved reports opens previous runs or exports JSON. New successful investigations and explicit archive replays save only under `studio_runs/`; failed/unfinished jobs are displayed in memory. Never count these interactive runs as additional frozen evaluation trials.

## Scientific safeguards
- Cohort SHA-256, archived V7 source-code hashes and (when present) V6 config/source-code hashes are checked before use. No original experiment code, datasets, review records or results are overwritten by this archive. The original dev-only conventional classifiers are refitted using the installed scikit-learn; archived replay uses saved probabilities exactly. Model tags/digests must match archived configuration for live mode. Model inference can differ from the archived execution because of runtime/hardware variations.
- Model inputs are explicitly restricted to query fields and evidence; no benchmark category, reported impact or target values are sent to the LLM. Data remain local, except any independent browser actions taken by the user. The studio uses only the localhost Ollama API and cached evidence. It does not fetch new public evidence or estimate actual live incidents.
- Server listens on 127.0.0.1 only. Request token and host checks protect state-changing endpoints. This is a single-user research prototype, not an internet-facing application.

## Verification
Executed in the authoring environment against the exact uploaded completed V7 and V6 archives: 12 V6 tests, 16 V7 tests, 13 Studio unit/HTTP integration tests (41 total). JS and shell syntax checks passed. Model responses were substituted only at the inference boundary for Studio tests; real proposal/critic/retrieval/verification functions executed. No live Qwen inference in the authoring environment. Chromium full-browser navigation was blocked by administrator policy; browser UI runtime on macOS is still to be verified. Optional `tests_studio/browser_check.py` documents the attempted browser integration; it requires Playwright and Chromium at `/usr/bin/chromium` and is not part of the Mac launch workflow.

Test locally if desired:

```bash
.venv_v5/bin/python -m unittest discover -s tests_studio -v
```
