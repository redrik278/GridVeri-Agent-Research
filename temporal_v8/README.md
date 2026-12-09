# GridVeri-Agent V8 — temporal validation

This release extends the V7 public research snapshot, without changing its frozen outputs. Author: Md. Redwan Ahmed. Primary 2025 holdout: 211 contexts; secondary residual 2024 holdout: 270; calibration: 53; development: 155. 13 methods, 6,942 new calibration/test method-case records (not independent incidents). Across campaigns: 32,478 evaluation slots; 12,478 classification records; 689 test contexts; 218 semantic judgments including repeat assessments.

The calibrated hybrid achieved 91.16% balanced accuracy in 2025, versus 90.45% numeric logistic and 90.64% text-numeric logistic. Paired month-block difference against numeric logistic +0.71 percentage points (95% interval -1.86 to +3.32); in 2024 -0.88 points (-2.51 to +0.73). No statistically established or consistent superiority. Retrospective reported-category classification, not causal attribution. The 249 invalid method paths include shared intermediate failures; none removed. The 90-record author-led, partly AI-assisted semantic assessment is not independent. One confirmed definite prediction lacked citations; judgments preserved unchanged.

## Verify without inference

From the repository root run `python3 temporal_v8/verify_temporal.py`. It verifies the public file manifest, all 39 metric groups and all 12 paired bootstrap intervals from the reduced ledger. Original 534 checkpoint fingerprints were checked against the private archive before release; they cannot be rechecked from this public snapshot alone. The ledger uses month blocks and release-local case identifiers, not original day or location keys. No model execution or source downloads are required for the public verification. The V7 root verifier should be run on its original tag, because it expects an exact V7 tree.

## Implementation and evidence access

`implementation/` retains original source files and original private input manifest for provenance. Do not regenerate or weaken that manifest: required private input files are deliberately omitted. The original launcher and some tests will not work until authorized input files and dependencies are restored separately. The original lock specifies Qwen3:4b, Ollama 0.40.19, Python 3.11.9 and exact library versions. `audit_private_archive.py` supports full verification with the authorized original archive and review export. Public verification is not a fresh inference replication.

Third-party raw annual workbooks/PDFs, normalized cohort inputs, NOAA narrative text, outage and grid observations, raw model outputs, private checkpoint files, review judgments and private review keys are excluded. Source manifests retain hashes and source URLs; source origin of the user-supplied annual workbooks was not independently authenticated. See DATA_RIGHTS.md in the V7 repository and RIGHTS.md here. No unpublished manuscript or cover letter is included.
