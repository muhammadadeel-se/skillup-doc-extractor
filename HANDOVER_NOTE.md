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
