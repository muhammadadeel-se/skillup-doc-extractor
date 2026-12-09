# Short Handover Note: What Was Done, What Was Left Out, and Next Steps

## 1. What Was Done
* **Unified End-to-End Pipeline (pp.py, Procfile, untime.txt):** Connected safe PDF ingestion (inspect_samples.py), strict JSON schema extraction (extraction_schema.py, extract_documents.py), deterministic domain validation (alidate_fields.py), dead-letter quarantine (error_handler.py), and three-metric accuracy reporting (ccuracy_report.py) into a live Flask operations console deployed at https://112233.pythonanywhere.com.
* **Separated Evaluation & CI Gate (ccuracy_report.py):** Kept Known-Template Field Accuracy (21/21 = 100.0%, gated at --min-accuracy 95.0), Unseen Holdout Field Accuracy (4/5 = 80.0%, informational), and Operational Batch Yield (4/7 = 57.1%, informational) strictly separate so regressions are caught without blocking on known corrupted files.
* **Production Operations & Verification (RUNBOOK.md, HANDOVER.md, 	ests/):** Added an on-call triage runbook, full handover documentation, 4 UI/CLI screenshots in docs/screenshots/, and a 13-test automated pytest suite (13 passed).

## 2. What Was Left Out (Intentional v1 Scope Boundaries)
* **Scanned / Image-Only OCR:** pypdf extracts embedded text streams only; rasterized PDFs without a text layer are intentionally routed to dead-letter quarantine (EMPTY_EXTRACTED_TEXT) rather than silently guessed.
* **Persistent Database & Auth:** v1 processes batches statelessly into output/ and quarantine/ without user login or multi-tenant storage, keeping deployment lightweight and dependency-free.
* **Corporate Suffix Regex Patch:** The local rule-based person_name extractor currently misses parenthesized corporate suffixes on the unseen holdout file (TechVista Solutions (Pvt.) Ltd.), leaving unseen holdout accuracy at 80.0% (4/5) while known academy templates stay at 100.0% (21/21).

## 3. What I Would Do Next (v2 Roadmap)
1. **Fix Local Corporate-Name Regex:** Extend the person_name pattern in extract_documents.py to support parenthesized legal suffixes such as (Pvt.) Ltd. and promote inv_2026_1142_corporate_holdout.pdf into the regression suite once verified.
2. **Add OCR Fallback for Scanned PDFs:** Route EMPTY_EXTRACTED_TEXT files through Tesseract or a vision-capable LLM fallback before sending them to quarantine.
3. **Add Scheduled Batch Ingestion & Webhook Alerts:** Trigger automated directory/email intake via cron and send Slack or email notifications whenever --min-accuracy 95.0 fails or quarantine volume spikes.
---

# SkillUp Academy, Client Handover & Architecture Summary

**Project:** Invoice & Form Data Extraction Pipeline (`skillup-doc-extractor`)  
**Prepared For:** SkillUp Academy Finance, Operations & Engineering Teams  
**Baseline Report Artifact:** `reports/accuracy_report.json` & `reports/accuracy_report.md`

---

## 1. Executive Summary & Live System

The SkillUp Academy extraction pipeline automates data capture from tuition invoices, corporate bulk-seat invoices, student enrollment forms, and course deferral/refund requests. It combines:
1. **Safe PDF Ingestion (`inspect_samples.py`):** Rejects 0-byte, truncated, corrupted, and non-PDF files before extraction.
2. **Strict Schema Extraction (`extraction_schema.py`, `extraction_prompt.py`, `extract_documents.py`):** Produces validated JSON (`extra="forbid"`) with ISO `YYYY-MM-DD` date normalization, numeric amounts, and explicit `missing_or_uncertain_fields` audit flags, wrapped in a 2-retry validation repair loop.
3. **Deterministic Domain Validation (`validate_fields.py`):** Enforces calendar date validity, `SUA-XXXX` student ID formatting, line-item math reconciliation, and 5% educational tax vs. corporate tax-exempt rules.
4. **Fault-Tolerant Batch Execution & Dead-Letter Quarantine (`error_handler.py`):** Isolates per-file failures so valid records export to `validated_records.json` while bad files route to `quarantine_report.json` with stage, error code, and remediation steps.
5. **Separated Accuracy, Holdout & Yield Reporting (`accuracy_report.py`):** Tracks known-template regression (`21/21 = 100.0%`), unseen-layout generalization (`4/5 = 80.0%`), and batch survival (`4/7 = 57.1%`) independently.
6. **Production Web Console & REST API (`app.py`, `Procfile`, `RUNBOOK.md`):** Unified browser interface and JSON API for single-document uploads, mixed batch runs, and live report inspection.

---

## 2. What Was Done, What Was Left Out & What to Do Next

### What Was Done (v1 Scope Delivered)
* Built deterministic sample generators (`generate_samples.py`) covering 4 known academy templates, 3 broken/unsupported edge cases, and 1 unseen corporate holdout invoice (`8` files total) with zero student PII.
* Implemented dual-mode extraction (`--mode local` zero-cost offline baseline and `--mode openai` live Structured Outputs with bounded schema repair).
* Implemented deterministic post-extraction business rule validation (`26/26` rule checks passing across valid academy documents).
* Built dead-letter quarantine batch processing (`0` unhandled crashes across mixed valid + broken folders) and per-code remediation actions.
* Built a three-metric accuracy & operations reporter (`reports/accuracy_report.{json,md}`) with no-survivorship-bias denominator retention and a `--min-accuracy 95.0` CI regression gate.
* Packaged the full workflow into a Gunicorn-ready Flask web console and REST API (`app.py` + `Procfile`) with `RUNBOOK.md` and `41`+ automated `pytest` assertions across all tasks.

### What Was Left Out (Explicit v1 Boundaries)
* **Scanned / Handwritten OCR:** v1 processes digitally generated text PDFs via `pypdf`; camera photos or handwritten forms require an OCR pre-processing stage.
* **Direct Accounting / LMS Database Sync:** v1 exports validated records to `validated_records.json` and API responses rather than writing directly into SkillUp Academy's ERP/LMS database.
* **Multi-User Authentication / RBAC on Web UI:** The Flask console ships stateless for internal/staging deployment; production internet exposure should sit behind SSO/reverse-proxy auth.

### What to Do Next (v2 Engineering Backlog)
1. **Fix Local `person_name` Regex on Parenthesized Corporate Suffixes (Priority 1):**
   * *Current Behavior & Temporary Workaround:* On unseen corporate invoices containing parenthesized legal suffixes (`Client: TechVista Solutions (Pvt.) Ltd.` in `holdout/inv_2026_1142_corporate_holdout.pdf`), `--mode local` falls back to `"Unknown"` (`4/5 = 80.0%`) because the local regex assumes parentheses on a name line only introduce `(Student ID: SUA-XXXX)`. Running `--mode openai` handles this layout today, **but `--mode openai` is a temporary workaround, not a fix**, relying on it indefinitely incurs ongoing per-document API costs.
   * *Real Fix:* Update the local `person_name` pattern in `extract_documents.py` to separate `(Student ID: ...)` metadata from corporate legal suffixes (`(Pvt.) Ltd.`, `(Ltd.)`, `(SMC-Pvt.)`), then graduate `holdout/inv_2026_1142_corporate_holdout.pdf` into the regression suite and add a new unseen holdout document.
2. **Add Tesseract / Cloud Vision OCR Fallback:** Route image-only PDFs (`page_count > 0` with empty extracted text) to OCR before schema extraction.
3. **Webhook / ERP Export Connector:** Push `validated_records.json` entries directly to SkillUp Academy's finance ledger with idempotency keys on `document_id`.

---

## 3. Key Engineering Decisions, Trade-Offs & Measured Results

| # | Decision | Trade-Off Accepted | Measured Result |
|---|---|---|---|
| 1 | Programmatic `reportlab` PDF generation (`generate_samples.py`) instead of scraping live student records | Does not test camera blur or handwritten ink noise | `0` student PII exposure; `100%` deterministic ground-truth anchor visibility (`21/21` fields) |
| 2 | Strict PDF parsing (`strict=True` + warning capture + explicit `(PdfReadError, OSError)`) | Rejects partially recoverable PDFs instead of salvaging partial pages | `3/3` broken/unsupported files caught cleanly at ingestion without silent total/tax loss |
| 3 | Unified strict JSON Schema (`extra="forbid"`, nullable fields, `missing_or_uncertain_fields`) | Leaves invoice-only fields `null`/empty on forms, slightly increasing JSON payload size | Single pipeline handles mixed batches without pre-sorting; `4/4` schema-valid outputs |
| 4 | Bounded 2-retry schema repair loop + dual `--mode local` / `--mode openai` execution | Adds up to 2 LLM round-trips on malformed JSON; local baseline is template-bound | `10/10` malformed-output test cases repaired; zero-cost offline CI verification |
| 5 | Separate deterministic domain validator (`validate_fields.py`) collecting all errors in one pass | Academy policy changes (e.g., 5% tax rate) require updating Python validation rules | `26/26` domain checks pass on valid docs; `7/7` negative suites rejected without burning LLM tokens |
| 6 | Hard-blocking math/date errors while audit-flagging missing optional `student_id` | Ops staff must review flagged null IDs on deferral/corporate docs | Valid corporate bulk invoices and deferral requests are not falsely blocked |
| 7 | Per-file error boundaries with dead-letter `quarantine_report.json` instead of batch abort | Ops must monitor a separate quarantine file alongside `validated_records.json` | `0/7` unhandled crashes on mixed batch; `4/4` valid docs exported while `3/3` bad files quarantined |
| 8 | Narrowed transient retry scope (`OpenAI(..., max_retries=0)` + explicit transient exceptions) | Requires wrapping SDK transient exceptions at the adapter boundary | `429`/`503` retry cleanly; `401`/quota fail fast; code bugs (`KeyError`/`TypeError`) surface immediately |
| 9 | Merging 0-byte PDFs and `PdfReadError` corrupt PDFs under `EMPTY_OR_CORRUPT_PDF` | Aggregates two ingestion failure causes into one telemetry counter | Unified recovery workflow for ops ("re-export PDF from billing/LMS portal") |
| 10 | Separating `field_accuracy` from `batch_yield` & scoring quarantined ground-truth docs as `0` | Produces more conservative accuracy numbers when regressions cause quarantines | Eliminates survivorship bias; verified via `(21 - 6) / 21 = 15 / 21 (71.4%)` worked example |
| 11 | Keeping `holdout_accuracy` (`4/5 = 80.0%`) separate from `field_accuracy` (`21/21 = 100.0%`) | Readers check two accuracy numbers instead of one blended average | Prevents known-template regressions from hiding inside a blended score |
| 12 | Setting CI regression gate at `--min-accuracy 95.0` on `field_accuracy` only | Allows a single isolated field miss (`20/21 = 95.2%`) without halting releases | Blocks multi-field regressions (`<= 19/21 = 90.5%`) and quarantines (`71.4%`) without false-alarm fatigue |

