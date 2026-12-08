# SkillUp Academy — Invoice & Form Data Foundation, Extraction, Validation, Error Handling & Accuracy Report

End-to-end, fault-tolerant document processing pipeline for SkillUp Academy invoices, enrollment forms, and deferral/refund requests—combining safe PDF ingestion, strict JSON-schema extraction, deterministic business rule validation, dead-letter quarantine error handling, and separated regression, holdout, and operational yield reporting.

## Quickstart & Verification

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Generate SkillUp Academy sample documents, edge cases & unseen holdout (Task 1 & Task 5):**
   ```bash
   python generate_samples.py
   python inspect_samples.py
   ```

3. **Inspect the extraction prompt & strict JSON schema (Task 2):**
   ```bash
   python extraction_schema.py
   python extraction_prompt.py
   ```
   Exports the strict JSON schema to `schema/skillup_extraction_schema.json` and previews the system/user prompt rules.

4. **Run structured extraction & measure baseline accuracy (Task 2):**
   ```bash
   # Evaluate the 4 known-template baseline documents (the full pipeline covers 8 files: 4 known templates + 3 edge cases + 1 unseen holdout)
   python extract_documents.py

   # Extract a single PDF into validated JSON
   python extract_documents.py samples/invoices/inv_2026_1041_clean.pdf --mode local

   # Run live OpenAI Structured Outputs with schema repair loop (requires OPENAI_API_KEY)
   # export OPENAI_API_KEY="sk-..."
   # python extract_documents.py --mode openai
   ```

5. **Run domain & business field validation (Task 3):**
   ```bash
   # Evaluate all 4 SkillUp Academy documents against academy field rules
   python validate_fields.py

   # Validate a single PDF end-to-end (extraction + business field rules)
   python validate_fields.py samples/invoices/inv_2026_1041_clean.pdf --mode local

   # Validate an already-extracted JSON payload file directly
   python validate_fields.py --json path/to/extracted.json
   ```

6. **Run fault-tolerant batch processing & error handling checks (Task 4):**
   ```bash
   # Scan the full mixed 'samples/' folder (4 valid PDFs + 3 broken edge-case files) without crashing
   python error_handler.py

   # Export clean records and quarantined failures to JSON files for operations review
   python error_handler.py samples --out output --mode local

   # Inspect structured error classification and recovery action on a single broken file
   python error_handler.py samples/edge_cases/corrupted_form.pdf
   ```

7. **Generate & check the SkillUp Academy Accuracy, Holdout & Operational Yield Report (Task 5):**
   ```bash
   # Evaluate all 8 files across the pipeline (4 known-template docs, 3 edge-case files in samples/, and 1 unseen holdout doc) and export reports/accuracy_report.{json,md}
   python accuracy_report.py --mode local

   # Enforce the ship-level Known-Template Field Accuracy CI regression gate (20/21 = 95.2% passes; <=19/21 = 90.5% blocks)
   python accuracy_report.py --mode local --min-accuracy 95.0
   ```

8. **Run all automated tests (Task 1 + Task 2 + Task 3 + Task 4 + Task 5):**
   ```bash
   pytest -q
   ```

## Sample & Holdout Dataset Coverage (8 Files Total)

* `samples/invoices/inv_2026_1041_clean.pdf` — Clean baseline tuition invoice (ISO `YYYY-MM-DD` date, itemized cohort and sandbox fees, 5% tax, PKR 52,500.00).
* `samples/invoices/inv_2026_1098_overlapping.pdf` — Corporate bulk-seat invoice with tight multi-column spacing and `DD/MM/YYYY` date (`24/11/2026`).
* `samples/forms/frm_enr_304_standard.pdf` — Student enrollment form with `[X]` / `[ ]` payment-plan checkboxes.
* `samples/forms/frm_rfd_089_misaligned.pdf` — Course deferral/refund form with shifted field coordinates, written date (`Nov 22, 2026`), and blank optional `Student ID`.
* `samples/edge_cases/` — Contains `empty_invoice.pdf`, `corrupted_form.pdf`, and `notes.txt` (`3` broken/unsupported files) to verify non-crashing error handling and dead-letter quarantine.
* `holdout/inv_2026_1142_corporate_holdout.pdf` — **Unseen Holdout Benchmark (`1` file):** Tests an unseen corporate invoice layout containing parenthesized legal suffixes (`Client: TechVista Solutions (Pvt.) Ltd.`) that the extractor was never tuned for; `person_name` falls back to `Unknown` (`4 / 5 = 80.0%`) while invoice ID, date, amount, and currency succeed, exercising live field-level mismatch reporting separately from the known-template regression baseline.

## Measured Results

### Task 1 — Document Ingestion & Safety Baseline (`python inspect_samples.py`)
| Metric | Measured Result | Notes |
|---|---|---|
| Valid Documents Parsed | `4 / 4` (100%) | Zero parser crashes across clean and messy layouts |
| Ground-Truth Anchor Visibility | `100.0%` (`21 / 21` fields) | Tight columns and shifted labels preserve all text tokens |
| Edge-Case Safe Rejection | `3 / 3` (100%) | Empty, corrupt, truncated, and non-PDF files rejected cleanly |

### Task 2 — Structured JSON Extraction & Validation Loop (`python extract_documents.py` & `pytest`)
| Metric | Measured Result | Notes |
|---|---|---|
| Schema-Valid Outputs | `4 / 4` (100%) | Every output passes `SkillUpExtractionResult` (`extra="forbid"`) |
| Ground-Truth Field Accuracy | `10