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

4. **Run structured extraction across the pipeline inputs (Task 2):**
   Evaluates the **8 files** in the pipeline (`4` known-template baseline PDFs in `samples/`, `3` broken/unsupported edge-case files in `samples/edge_cases/`, and `1` unseen corporate holdout PDF in `holdout/` when running the full accuracy suite; `extract_documents.py` runs the `4` known-template baseline PDFs directly):
   ```bash
   # Extract the 4 known-template baseline PDFs in samples/ (uses OPENAI_API_KEY if set, otherwise offline local baseline)
   python extract_documents.py

   # Extract a single PDF into validated JSON
   python extract_documents.py samples/invoices/inv_2026_1041_clean.pdf --mode local

   # Run live OpenAI Structured Outputs with schema repair loop (requires OPENAI_API_KEY)
   # export OPENAI_API_KEY="sk-..."
   # python extract_documents.py --mode openai
   ```

5. **Run domain & business field validation (Task 3):**
   ```bash
   # Validate the 4 known-template baseline PDFs against academy field rules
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

7. **Generate & check `reports/accuracy_report.{json,md}` and the `--min-accuracy 95.0` gate (Task 5):**
   Generates `reports/accuracy_report.json` and `reports/accuracy_report.md` across all **8 files** (`4` known templates + `3` edge cases + `1` unseen holdout). Three separated numbers are reported: `field_accuracy` (known templates — 21 fields across 4 PDFs, **gated**), `holdout_accuracy` (unseen corporate layout, **informational**), and `batch_yield` (quarantine survival across mixed `samples/`, **informational**). **The `--min-accuracy 95.0` gate applies only to `field_accuracy` (the 21 known-template fields)**, not `holdout_accuracy` or `batch_yield`:
   ```bash
   # Print all 8 pipeline input files grouped by samples/ and holdout/
   python accuracy_report.py --list-inputs

   # Generate reports/accuracy_report.{json,md} and print field_accuracy, holdout_accuracy, and batch_yield
   python accuracy_report.py --mode local

   # Run the CI regression gate (applies ONLY to field_accuracy's 21 known-template fields: 20/21 = 95.2% passes; <=19/21 = 90.5% blocks)
   python accuracy_report.py --mode local --min-accuracy 95.0
   ```

8. **Run all automated tests (Task 1 + Task 2 + Task 3 + Task 4 + Task 5):**
   ```bash
   pytest -q
   ```

## Sample & Holdout Dataset Coverage (8 Files: 4 Known Templates + 3 Edge Cases + 1 Unseen Holdout)

Run `python accuracy_report.py --list-inputs` to print all 8 paths directly from the manifests and batch directory:

* `samples/invoices/inv_2026_1041_clean.pdf` — Known template 1: Clean baseline tuition invoice (ISO `YYYY-MM-DD` date, itemized cohort and sandbox fees, 5% tax, PKR 52,500.00).
* `samples/invoices/inv_2026_1098_overlapping.pdf` — Known template 2: Corporate bulk-seat invoice with tight multi-column spacing and `DD/MM/YYYY` date (`24/11/2026`).
* `samples/forms/frm_enr_304_standard.pdf` — Known template 3: Student enrollment form with `[X]` / `[ ]` payment-plan checkboxes.
* `samples/forms/frm_rfd_089_misaligned.pdf` — Known template 4: Course deferral/refund form with shifted field coordinates, written date (`Nov 22, 2026`), and blank optional `Student ID`.
* `samples/edge_cases/` — Edge cases (`3` files): `empty_invoice.pdf` (0-byte PDF), `corrupted_form.pdf` (damaged PDF), and `notes.txt` (non-PDF file) to verify non-crashing error handling and dead-letter quarantine.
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
| Ground-Truth Field Accuracy | `100.0%` (`21 / 21` fields) | Dates normalized to ISO `YYYY-MM-DD`; amounts parsed as floats |
| Null-Safe Blank Field Handling | `100%` (`student_id: null`) | Blank `Student ID` on refund form flagged without hallucination |
| Validation Retry Loop Coverage | `10 / 10` edge cases | Repairs prose drift, type errors, and nested items within `max_retries=2` |

### Task 3 — Business & Domain Field Validation (`python validate_fields.py` & `pytest`)
| Metric | Measured Result | Notes |
|---|---|---|
| Field-Valid SkillUp Documents | `4 / 4` (100%) | Passes ID format, calendar date, tax reconciliation, and form rules |
| Domain Rule Checks Passed | `100.0%` (`26 / 26` checks) | Verifies `SUA-XXXX` pattern, `raw_date` alignment, and 5% tax/exempt math |
| Negative & Edge-Case Rejection | `7 / 7` failure suites | Catches bad IDs, Feb 30 dates, line-item math errors, and unflagged nulls |

### Task 4 — Fault-Tolerant Batch Execution & Error Handling (`python error_handler.py` & `pytest`)
| Metric | Measured Result | Notes |
|---|---|---|
| Operational Batch Yield | `4 / 7` (`57.1%`) | Clean yield across the mixed `samples/` batch (`4` valid PDFs exported vs. `3` broken files quarantined) |
| Mixed Batch Unhandled Crashes | `0 / 7` (0% crash rate) | Processes valid and broken files in one run without halting |
| Valid Records Exported | `4 / 4` (100% of valid docs) | Written cleanly to `validated_records.json` |
| Broken Inputs Quarantined | `3 / 3` (`EMPTY_OR_CORRUPT_PDF`: 2, `UNSUPPORTED_FILE_TYPE`: 1) | Logged to `quarantine_report.json` with stage, code, and recovery action |
| Error-Handling Failure Suites | `7 / 7` failure scenarios | Covers empty paths, missing files, corrupt PDFs, business violations, 401/quota fail-fast, transient retries, and immediate propagation of programming bugs |

### Task 5 — Extraction Accuracy, Holdout & Operational Yield Report (`python accuracy_report.py` & `pytest`)
> **How to read the three numbers:** **`100.0%` (`21 / 21`)** answers *"did we break a known template?"*, **`80.0%` (`4 / 5`)** answers *"how does it do on a layout it has not seen?"*, and **`57.1%` (`4 / 7`)** answers *"how much of the batch survived?"* (the quarantine working as intended, not a failure).

| Metric | Audience | Measured Result | Notes |
|---|---|---|---|
| Known-Template Field Accuracy (`field_accuracy`) | Regression Gate (ML / Engineering) | `21 / 21` (`100.0%`) | Exact field matches across all `4` known SkillUp academy templates (`document_id`, `date`, `person_name`, `student_id`, `total_amount`, `currency`, `track`, `payment_mode`); **only metric gated by `--min-accuracy 95.0`** |
| Unseen Holdout Field Accuracy (`holdout_accuracy`) | Generalization Benchmark (ML / Product) | `4 / 5` (`80.0%`) | Informational benchmark on unseen corporate invoice layout (`holdout/inv_2026_1142_corporate_holdout.pdf`, `Client: TechVista Solutions (Pvt.) Ltd.`); `person_name` falls back to `Unknown` while invoice ID, date, amount, and currency match |
| Operational Batch Yield (`batch_yield`) | Operations Health (Finance / Ops) | `4 / 7` (`57.1%`) | Informational operations metric across mixed `samples/` (`4` clean records vs. `3` quarantined edge files, `0` crashes) |
| Quarantined Ground-Truth Worked Example | Audit / Regression Integrity | `(21 - 6) / 21 = 15 / 21` (`71.4%`) | Code-computed example (`compute_quarantine_worked_example`): if `samples/invoices/inv_2026_1041_clean.pdf` (`6` fields) is quarantined, its `6` fields stay in the `21`-field denominator and score `0` |
| Report Artifacts & Failure Suites | Client / CI Readiness | `reports/accuracy_report.{json,md}` + `5 / 5` failure checks | Covers `--list-inputs`, PDF-text-verified holdout mismatch, quarantined ground-truth denominator retention, `None`/empty paths, missing/corrupt manifest, and `--min-accuracy 95.0` gate |

## Engineering Decisions & Trade-Offs

* **Decision 1 (Task 1) — Programmatic PDF generation (`reportlab`) with `ground_truth.json`:** Built a deterministic generator for SkillUp Academy invoices and forms rather than scraping public templates.
  * **Trade-Off:** Generated digital PDFs do not cover camera blur or handwritten ink noise, and artificial text overlap is avoided in favor of tight-column spacing, shifted coordinates, mixed date formats, and missing optional fields. In return, there is zero student PII risk and exact ground-truth labels for automated accuracy scoring.
* **Decision 2 (Task 1) — Strict PDF parsing (`strict=True` + warning capture + explicit `(PdfReadError, OSError)`):** Treated `pypdf` truncation warnings as corrupted and caught only explicit parser/I/O errors.
  * **Trade-Off:** Rejects partially recoverable PDFs instead of salvaging partial pages, preventing silent loss of tax or total lines at the bottom of truncated invoices without hiding real code bugs.
* **Decision 3 (Task 2) — Unified strict JSON Schema (`extra="forbid"`, nullable optional fields, and `missing_or_uncertain_fields`):** Used a single strict schema across invoices, enrollment forms, and refund forms rather than three separate schemas, requiring both `raw_date` and normalized ISO `issue_date`.
  * **Trade-Off:** A unified schema leaves invoice-only fields (`line_items`, `total_amount`) empty or `null` on enrollment forms, slightly increasing payload size. In return, SkillUp Academy staff can drop any mixed batch of PDFs into one pipeline without pre-sorting document types, and downstream database/CSV exports receive a consistent column structure with explicit audit flags for blank fields.
* **Decision 4 (Task 2) — Bounded schema validation & repair loop (`extract_with_validation_loop`) + dual-mode execution:** Wrapped LLM extraction in a parse-and-validate loop (`max_retries=2`) that sends back intact minimal JSON snippets (isolating nested list elements) on schema errors and truncated text on non-JSON prose, paired with an offline `--mode local` baseline.
  * **Trade-Off:** Retries add up to 2 extra LLM round-trips on malformed outputs and the local regex baseline will not generalize to unseen vendor templates like `gpt-4o-mini` does, but together they eliminate silent prose/schema drift in production while guaranteeing zero-cost offline verification.
* **Decision 5 (Task 3) — Separate deterministic domain field validator (`validate_fields.py`) collecting all field errors in one pass:** Decoupled SkillUp Academy business rules (calendar validity, `raw_date` vs `issue_date` consistency, `SUA-XXXX` ID format, line-item multiplication, and 5% educational tax vs. corporate tax-exempt reconciliation) from LLM schema parsing, reporting every failing field together rather than failing fast on the first error.
  * **Trade-Off:** Adds a post-extraction module whose deterministic rules (such as the 5% tax rate or `SUA-XXXX` ID pattern) must be updated if academy billing policies change. In return, arithmetic or source-document discrepancies never burn extra LLM retry tokens, and operations staff get a complete list of every field issue on a document in a single run.
* **Decision 6 (Task 3) — Hard-blocking invalid values vs. audit-flagging missing optional IDs:** Required `course_or_track` and `payment_mode_or_status` as hard checks on enrollment/refund forms and required line-item math reconciliation on invoices, while allowing `student_id: null` on corporate invoices and deferral/refund forms *only* when explicitly recorded in `missing_or_uncertain_fields` (emitting an operations warning).
  * **Trade-Off:** Permits records with blank `student_id` to enter downstream queues rather than rejecting the whole document, requiring student-ops staff to resolve flagged IDs before processing refunds; however, it avoids blocking legitimate corporate bulk invoices and deferral requests where a student omitted their ID.
* **Decision 7 (Task 4) — Per-file error boundaries with dead-letter quarantine reports (`error_handler.py`) instead of fail-fast batch aborts:** Isolated every document inside `process_document_safely` so one corrupt PDF, empty input, or business rule violation never terminates a batch run, exporting valid records to `validated_records.json` and routing failures with stage, error code, and `recommended_action` to `quarantine_report.json`.
  * **Trade-Off:** Operations staff must monitor a separate quarantine file rather than assuming a zero exit code means every file in the input folder succeeded, and writing two output artifacts adds slight I/O overhead. In return, legitimate student enrollments and corporate invoices are never blocked by a single malformed upload.
* **Decision 8 (Task 4) — Narrowed transient retry scope (`DEFAULT_RETRYABLE_EXCEPTIONS`) vs. fail-fast non-retryable and internal faults (`run_with_transient_retry`):** Configured `OpenAI(..., max_retries=0)` and narrowed `run_with_transient_retry` to catch only explicit transient network/API exceptions (`TransientPipelineError`, `TimeoutError`, `ConnectionError`) rather than bare `Exception`. Temporary rate limits (`429`), `503` overloads, and timeouts retry with bounded exponential backoff, `401` authentication failures and `insufficient_quota` billing limits return immediately via `NonRetryablePipelineError`, and internal programming errors (`KeyError`, `TypeError`, `AttributeError`) propagate immediately without being swallowed or retried.
  * **Trade-Off:** Requires wrapping SDK-specific transient exceptions (`RateLimitError`, `APITimeoutError`, `APIConnectionError`, `InternalServerError`) into `TransientPipelineError` at the API adapter boundary instead of relying on a generic catch-all. In return, real code bugs surface immediately on attempt 1 rather than burning retry backoff delays.
* **Decision 9 (Task 4) — Merging 0-byte empty PDFs and `PdfReadError` corrupted/truncated PDFs under `EMPTY_OR_CORRUPT_PDF`:** Both 0-byte uploads (`empty_invoice.pdf`, caught by the pre-parser size guard) and structurally damaged or truncated PDFs (`corrupted_form.pdf`, caught by `pypdf`'s `PdfReadError`) are mapped to the single quarantine code `EMPTY_OR_CORRUPT_PDF`.
  * **Trade-Off:** Merging two distinct ingestion failure mechanisms into one error code sacrifices granular telemetry in `error_breakdown` (ops cannot distinguish an interrupted 0-byte upload from a malformed LMS export without reading `error_message`). In return, finance and operations staff receive one unified quarantine bucket with a single, identical remediation step ("re-export or re-download the PDF from the billing/LMS portal") instead of maintaining duplicate recovery workflows.
* **Decision 10 (Task 5) — Separating Ground-Truth Field Accuracy from Operational Batch Yield and scoring quarantined ground-truth documents as `0` in the denominator (`accuracy_report.py`):** Kept extraction quality (`21 / 21 = 100.0%` across `ground_truth.json`) strictly separate from operational batch throughput (`4 / 7 = 57.1%` across the mixed `samples/` directory), while retaining quarantined ground-truth documents in the field-accuracy denominator with `0` matched fields (verified via `compute_quarantine_worked_example`: `(21 - 6) / 21 = 15 / 21 = 71.4%`).
  * **Trade-Off:** Reporting separate metrics and penalizing quarantined ground-truth documents in the denominator produces lower, more conservative accuracy figures whenever a pipeline regression causes valid documents to fail validation, and requires maintaining separate report sections instead of one blended percentage. In return, it eliminates survivorship bias (where broken documents silently vanish from the denominator to inflate accuracy) and gives ML engineers and finance/ops teams exact, unmixed signals for their respective decisions.
* **Decision 11 (Task 5) — Reporting the Unseen Holdout Set (`4 / 5 = 80.0%`) separately from the Known-Template Regression Baseline (`21 / 21 = 100.0%`):** Evaluated `holdout/inv_2026_1142_corporate_holdout.pdf` (an unseen Pakistani corporate invoice layout with parenthesized `Client: TechVista Solutions (Pvt.) Ltd.`) in its own holdout benchmark table rather than folding it into `samples/ground_truth.json` as a blended `25 / 26 (96.2%)`.
  * **Trade-Off:** Produces two field-accuracy numbers instead of one single headline percentage, requiring readers to check both the regression gate and the generalization benchmark. In return, a regression on an existing SkillUp template cannot hide inside a blended average, and the holdout explicitly surfaces real generalization gaps (`person_name` falling back to `Unknown` on parenthesized company names) without weakening the `95.0%` CI regression threshold.