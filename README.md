# SkillUp Academy — Invoice & Form Data Foundation, Extraction, Validation, Error Handling, Accuracy Report & Production Handover

End-to-end, fault-tolerant document processing system for **SkillUp Academy** invoices, enrollment forms, and deferral/refund requests—combining safe PDF ingestion, strict JSON-schema extraction, deterministic business rule validation, dead-letter quarantine error handling, three-metric accuracy & yield reporting, and a deployable Flask/Gunicorn operations console.

## Live Deployment & Handover Docs

* **Live Production Console (Railway):** `https://skillup-doc-extractor-production.up.railway.app` *(update with your active Railway public domain after deploy)*
* **Client Handover Document:** [`HANDOVER.md`](HANDOVER.md) — Executive overview, scope boundaries, v2 backlog (`person_name` local regex fix vs. temporary `--mode openai` workaround), and all 12 engineering decisions & trade-offs.
* **Production Operations & On-Call Runbook:** [`RUNBOOK.md`](RUNBOOK.md) — Startup checks, **2 AM CI Gate Failure Triage**, quarantine resolution workflows, and alert severity matrix.

## Architecture & How All 6 Tasks Work Together

1. **Task 1 — Sample & Holdout Data Foundation (`generate_samples.py`, `inspect_samples.py`):** Generates deterministic SkillUp Academy PDFs (`4` known-template documents, `3` broken/unsupported edge cases, and `1` unseen corporate holdout invoice = `8` files total) with zero student PII and strict PDF integrity checks.
2. **Task 2 — Strict JSON Extraction & Repair Loop (`extraction_schema.py`, `extraction_prompt.py`, `extract_documents.py`):** Extracts structured JSON (`extra="forbid"`) with ISO `YYYY-MM-DD` date normalization, numeric amounts, and `missing_or_uncertain_fields` audit flags, wrapped in a bounded 2-retry schema repair loop (`--mode local` offline baseline or `--mode openai` live Structured Outputs).
3. **Task 3 — Deterministic Domain Field Validation (`validate_fields.py`):** Enforces calendar validity, `SUA-XXXX` student ID format, line-item math reconciliation, and 5% educational tax vs. corporate tax-exempt rules in a single pass.
4. **Task 4 — Fault-Tolerant Batch Execution & Dead-Letter Quarantine (`error_handler.py`):** Wraps every document in per-file error boundaries so clean records export to `validated_records.json` while corrupt/invalid files route to `quarantine_report.json` with `stage`, `error_code`, and `recommended_action` (`0` unhandled crashes).
5. **Task 5 — Accuracy, Holdout & Operational Yield Reporting (`accuracy_report.py`):** Generates `reports/accuracy_report.{json,md}` separating `field_accuracy` (`21/21 = 100.0%`, gated at `--min-accuracy 95.0`), `holdout_accuracy` (`4/5 = 80.0%`, informational), and `batch_yield` (`4/7 = 57.1%`, informational), with no-survivorship-bias denominator scoring.
6. **Task 6 — Production Web Console, API & Handover (`app.py`, `Procfile`, `RUNBOOK.md`, `HANDOVER.md`):** Exposes a unified web dashboard (`/`, `/extract`) and REST endpoints (`/health`, `/api/report`, `/api/batch`, `/api/extract`) ready for Gunicorn/Railway deployment.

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

4. **Run structured extraction across the pipeline inputs (Task 2):**
   Evaluates the **8 files** in the pipeline (`4` known-template baseline PDFs in `samples/`, `3` broken/unsupported edge-case files in `samples/edge_cases/`, and `1` unseen corporate holdout PDF in `holdout/` when running the full accuracy suite; `extract_documents.py` runs the `4` known-template baseline PDFs directly):
   ```bash
   python extract_documents.py
   python extract_documents.py samples/invoices/inv_2026_1041_clean.pdf --mode local
   ```

5. **Run domain & business field validation (Task 3):**
   ```bash
   python validate_fields.py
   python validate_fields.py samples/invoices/inv_2026_1041_clean.pdf --mode local
   ```

6. **Run fault-tolerant batch processing & dead-letter quarantine (Task 4):**
   ```bash
   python error_handler.py
   python error_handler.py samples --out output --mode local
   ```

7. **Generate & check `reports/accuracy_report.{json,md}` and the `--min-accuracy 95.0` gate (Task 5):**
   Generates `reports/accuracy_report.json` and `reports/accuracy_report.md` across all **8 files** (`4` known templates + `3` edge cases + `1` unseen holdout). Three separated numbers are reported: `field_accuracy` (known templates — 21 fields across 4 PDFs, **gated**), `holdout_accuracy` (unseen corporate layout, **informational**), and `batch_yield` (quarantine survival across mixed `samples/`, **informational**). **The `--min-accuracy 95.0` gate applies only to `field_accuracy` (the 21 known-template fields)**:
   ```bash
   python accuracy_report.py --list-inputs
   python accuracy_report.py --mode local
   python accuracy_report.py --mode local --min-accuracy 95.0
   ```

8. **Run the production web console locally & execute all automated tests (Task 6):**
   ```bash
   # Start the Flask web console on http://localhost:8000
   python app.py

   # Or run with production Gunicorn WSGI server
   gunicorn app:app --bind 0.0.0.0:8000

   # Run the complete end-to-end automated test suite (Tasks 1–6)
   pytest -q
   ```

## Screenshots of Each Main Part

### 1. Live Document Upload, Extraction & Validation Console (`/` & `/extract`)
![Live Document Extraction Console](docs/screenshots/01_upload_extraction.png)

### 2. Mixed Batch Processing & Dead-Letter Quarantine Report (`samples/` — 7 Files)
![Mixed Batch & Quarantine Report](docs/screenshots/02_batch_quarantine.png)

### 3. Three-Metric Accuracy, Holdout Mismatch & Denominator Report (`reports/accuracy_report.md`)
![Accuracy & Holdout Mismatch Diagnosis](docs/screenshots/03_accuracy_report.png)

### 4. Automated Test Suite & `--min-accuracy 95.0` CI Gate Verification (`pytest -q`)
![CI Gate & Pytest Verification](docs/screenshots/04_ci_gate_tests.png)

## What Was Done, What Was Left Out & What to Do Next

* **What Was Done:** Delivered a complete, non-placeholder extraction, validation, quarantine, reporting, and web-deployment pipeline for SkillUp Academy (`8` benchmark/edge files, `3` separated headline metrics, `--min-accuracy 95.0` CI regression gate, `RUNBOOK.md` with 2 AM triage steps, `HANDOVER.md`, and automated tests across Tasks 1–6).
* **What Was Left Out:** Scanned/handwritten image OCR, direct ERP/LMS database write connectors, and SSO authentication on the staging web UI (documented in [`HANDOVER.md`](HANDOVER.md)).
* **What We Would Do Next (v2):** Fix the local `person_name` regex in `extract_documents.py` so parenthesized corporate suffixes like `TechVista Solutions (Pvt.) Ltd.` parse natively without relying on `--mode openai` (which is a temporary workaround, not a permanent fix), graduate the holdout invoice into the regression suite, and add OCR pre-processing for scanned PDFs.

## Sample & Holdout Dataset Coverage (8 Files: 4 Known Templates + 3 Edge Cases + 1 Unseen Holdout)

Run `python accuracy_report.py --list-inputs` to print all 8 paths directly from the manifests and batch directory:

* `samples/invoices/inv_2026_1041_clean.pdf` — Known template 1: Clean baseline tuition invoice (ISO `YYYY-MM-DD` date, itemized cohort and sandbox fees, 5% tax, PKR 52,500.00).
* `samples/invoices/inv_2026_1098_overlapping.pdf` — Known template 2: Corporate bulk-seat invoice with tight multi-column spacing and `DD/MM/YYYY` date (`24/11/2026`).
* `samples/forms/frm_enr_304_standard.pdf` — Known template 3: Student enrollment form with `[X]` / `[ ]` payment-plan checkboxes.
* `samples/forms/frm_rfd_089_misaligned.pdf` — Known template 4: Course deferral/refund form with shifted field coordinates, written date (`Nov 22, 2026`), and blank optional `Student ID`.
* `samples/edge_cases/` — Edge cases (`3` files): `empty_invoice.pdf` (0-byte PDF), `corrupted_form.pdf` (damaged PDF), and `notes.txt` (non-PDF file) to verify non-crashing error handling and dead-letter quarantine.
* `holdout/inv_2026_1142_corporate_holdout.pdf` — **Unseen Holdout Benchmark (`1` file):** Tests an unseen corporate invoice layout containing parenthesized legal suffixes (`Client: TechVista Solutions (Pvt.) Ltd.`) that the extractor was never tuned for; `person_name` falls back to `Unknown` (`4 / 5 = 80.0%`) while invoice ID, date, amount, and currency succeed, exercising live field-level mismatch reporting separately from the known-template regression baseline.

## Measured Results Summary

> **How to read the three numbers:** **`100.0%` (`21 / 21`)** answers *"did we break a known template?"*, **`80.0%` (`4 / 5`)** answers *"how does it do on a layout it has not seen?"*, and **`57.1%` (`4 / 7`)** answers *"how much of the batch survived?"* (the quarantine working as intended, not a failure).

| Pipeline Stage | Metric | Measured Result | Notes |
|---|---|---|---|
| Task 1 — Ingestion | Valid Docs / Safe Edge Rejections | `4 / 4` valid, `3 / 3` rejected | Zero parser crashes; `21/21` ground-truth anchors visible |
| Task 2 — Extraction | Schema-Valid Outputs | `4 / 4` (`100.0%`) | `SkillUpExtractionResult` (`extra="forbid"`), 2-retry repair loop |
| Task 3 — Validation | Domain Business Rule Checks | `26 / 26` (`100.0%`) | Calendar dates, `SUA-XXXX`, line-item math, 5% tax vs. exempt |
| Task 4 — Error Handling | Operational Batch Yield (`batch_yield`) | `4 / 7` (`57.1%`), `0` crashes | `4` clean records exported; `3` broken files quarantined with recovery steps |
| Task 5 — Regression Gate | Known-Template Accuracy (`field_accuracy`) | `21 / 21` (`100.0%`) | Gated at `--min-accuracy 95.0` (`20/21 = 95.2%` passes; `<=19/21 = 90.5%` blocks) |
| Task 5 — Holdout Benchmark | Unseen Holdout Accuracy (`holdout_accuracy`) | `4 / 5` (`80.0%`) | Informational benchmark; surfaces `person_name` miss on `(Pvt.) Ltd.` |
| Task 6 — Web & API Deploy | Endpoints & Handover Suite | `13 / 13` tests passing | `/health`, `/`, `/extract`, `/api/report`, `/api/batch`, `/api/extract`, `RUNBOOK.md`, `HANDOVER.md` |

## Engineering Decisions & Trade-Offs

Full rationale and trade-off analysis for all **12 engineering decisions** across Tasks 1–6 are documented in [`HANDOVER.md`](HANDOVER.md) (Section 3).