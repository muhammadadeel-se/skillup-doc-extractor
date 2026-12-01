# SkillUp Academy — Invoice & Form Data Foundation & Structured Extraction

Data foundation, safe PDF validation, and strict JSON-schema extraction pipeline for SkillUp Academy invoices, enrollment forms, and deferral/refund requests.

## Quickstart & Verification

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Generate SkillUp Academy sample documents & edge cases (Task 1):**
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

4. **Run structured extraction & measure accuracy against ground truth:**
   ```bash
   # Evaluate all 4 SkillUp Academy documents (uses OPENAI_API_KEY if set, otherwise offline local baseline)
   python extract_documents.py

   # Extract a single PDF into validated JSON
   python extract_documents.py samples/invoices/inv_2026_1041_clean.pdf --mode local

   # Run live OpenAI Structured Outputs with schema repair loop (requires OPENAI_API_KEY)
   # export OPENAI_API_KEY="sk-..."
   # python extract_documents.py --mode openai
   ```

5. **Run all automated tests (Task 1 + Task 2):**
   ```bash
   pytest -q
   ```

## Sample Dataset Coverage

* `samples/invoices/inv_2026_1041_clean.pdf` — Clean baseline tuition invoice (ISO `YYYY-MM-DD` date, itemized cohort and sandbox fees, 5% tax, PKR 52,500.00).
* `samples/invoices/inv_2026_1098_overlapping.pdf` — Corporate bulk-seat invoice with tight multi-column spacing and `DD/MM/YYYY` date (`24/11/2026`).
* `samples/forms/frm_enr_304_standard.pdf` — Student enrollment form with `[X]` / `[ ]` payment-plan checkboxes.
* `samples/forms/frm_rfd_089_misaligned.pdf` — Course deferral/refund form with shifted field coordinates, written date (`Nov 22, 2026`), and blank optional `Student ID`.
* `samples/edge_cases/` — Contains `empty_invoice.pdf`, `corrupted_form.pdf`, and `notes.txt` to verify non-crashing error handling.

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
| Validation Retry Loop Coverage | `10 / 10` edge cases | Repairs prose drift, type errors, and bad dates within `max_retries=2` |

## Engineering Decisions & Trade-Offs

* **Decision 1 (Task 1) — Programmatic PDF generation (`reportlab`) with `ground_truth.json`:** Built a deterministic generator for SkillUp Academy invoices and forms rather than scraping public templates.
  * **Trade-Off:** Generated digital PDFs do not cover camera blur or handwritten ink noise, and artificial text overlap is avoided in favor of tight-column spacing, shifted coordinates, mixed date formats, and missing optional fields. In return, there is zero student PII risk and exact ground-truth labels for automated accuracy scoring.
* **Decision 2 (Task 1) — Strict PDF parsing (`strict=True` + warning capture + explicit `(PdfReadError, OSError)`):** Treated `pypdf` truncation warnings as corrupted and caught only explicit parser/I/O errors.
  * **Trade-Off:** Rejects partially recoverable PDFs instead of salvaging partial pages, preventing silent loss of tax or total lines at the bottom of truncated invoices without hiding real code bugs.
* **Decision 3 (Task 2) — Unified strict JSON Schema (`extra="forbid"`, nullable optional fields, and `missing_or_uncertain_fields`):** Used a single strict schema across invoices, enrollment forms, and refund forms rather than three separate schemas, requiring both `raw_date` and normalized ISO `issue_date`.
  * **Trade-Off:** A unified schema leaves invoice-only fields (`line_items`, `total_amount`) empty or `null` on enrollment forms, slightly increasing payload size. In return, SkillUp Academy staff can drop any mixed batch of PDFs into one pipeline without pre-sorting document types, and downstream database/CSV exports receive a consistent column structure with explicit audit flags for blank fields.
* **Decision 4 (Task 2) — Bounded schema validation & repair loop (`extract_with_validation_loop`) + dual-mode execution:** Wrapped LLM extraction in a parse-and-validate loop (`max_retries=2`) that re-prompts with `"Return ONLY valid JSON matching this schema: ..."` and the exact Pydantic error on failure, paired with an offline `--mode local` baseline.
  * **Trade-Off:** Retries add up to 2 extra LLM round-trips on malformed outputs and the local regex baseline will not generalize to unseen vendor templates like `gpt-4o-mini` does, but together they eliminate silent prose/schema drift in production while guaranteeing zero-cost offline verification.