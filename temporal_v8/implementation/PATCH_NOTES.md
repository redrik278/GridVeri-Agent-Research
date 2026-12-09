# Pre-inference correction: annual EIA coverage

The initial Mac run stopped before scientific model inference at the 2023 month gate. The official EIA Table B.2 contains August reporting rows with missing event-start dates, often with July restoration dates. The original gate counted only parsed incident-start months, conflating report coverage and usable incident dates.

Source: https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=table_b_2

The corrected gate counts reporting months independently, records valid start-date months and invalid date counts, and retains exclusion of missing or invalid incident dates. No restoration dates are substituted, and no records or labels are invented. The primary holdout still requires at least 20 eligible cases per class and six incident month blocks. Previously excluded dates, methods, calibration, model, and all original scientific results are unchanged. This change precedes new holdout inference. The raw source is not modified.

Two regression tests cover the reported failure and genuinely incomplete reporting months. Fixtures are software checks only. Live data acquisition and model inference are not claimed to have run in the packaging environment.

## Pre-inference reference-source amendment

After the first coverage correction, the EIA 2023 table had 158 reporting rows, 52 eligible residual contexts after deduplication, and failed the 20-per-class/six-month feasibility gate. EIA Jan–Mar 2024 yielded 10 residual contexts. No scientific model inference was performed. The original audit is retained as `run/cohort_gate_before_doe_amendment.json` when present.

The primary reference source is changed to the complete archived original-format 2023 DOE workbook deposited at https://zenodo.org/records/15507759 (publisher MD5 `d5765cf10ef905899bcedcc88f95231b`). This is a secondary deposit of DOE-format records, not a new official DOE-hosted validation source. The EIA 2023 audit is retained only for source diagnosis. Do not merge the two sources or count duplicated events as extra evidence. The same native event-category mapping, exact geography parsing, 50 prior-date exclusions, overlap rules, 20-per-class and six-month minimum, and full reporting-month coverage requirement apply. All eligible workbook contexts are retained if the gate passes; no selective source switching based on model results. The source switch was motivated by observed label-availability failure and must be disclosed in any paper.

The Zenodo landing page and publisher checksum were verified; workbook bytes could not be downloaded in the packaging environment. Parser and fail-closed tests use software fixtures, not empirical records. Actual workbook schema, byte integrity, eligible cohort size and new model inference remain unverified until the Mac executes them. If the amended source fails the same gate, stop: do not decrease the threshold, restore excluded dates or substitute labels.

## Pre-inference 2025 temporal amendment
2023 archived DOE failed with 7 weather / 141 non-weather. Author supplied full annual 2024 and 2025 exports. Eligibility computed before model inference: 2024 270, 2025 211; both class/month gates pass. Reference switch based on availability, not model performance. Original failed protocol and tests retained in extension.py; extension_2025.py is the new launcher target. New directory avoids mixing checkpoints. Category mapping unchanged; new geography adapter rejects unknown segments and handles county/state and compact names. Acquisition still requires live access to NOAA, EIA-930 and EAGLE-I. The supplied files are locally hash-pinned, not independently authenticated.

## Figshare metadata repair (2026-12-08)
- Accept the documented `download_url` key, with legacy `downloadUrl` fallback; reject missing/non-HTTPS URLs and retain exact annual filename selection and publisher MD5 enforcement.
- Normalize MD5 case before acquisition. No changes to cohorts, eligibility, inference, calibration, evaluation, or checkpoint semantics.
- Five new software-only regression tests: documented field, legacy field, missing URL, non-HTTPS URL, invalid file checksum. The original code failed four of these; all 39 tests pass after repair in the authoring environment.
- The live 2025 metadata endpoint could not be independently fetched here; the actual file download and real scientific evaluation still require the Mac run. Reuse existing raw and prepared-year checkpoints. Do not remove `raw/` or `run/`.
