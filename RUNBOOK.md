# SkillUp Academy — Production Operations & On-Call Runbook

This runbook covers daily batch operations, quarantine resolution, service health checks, and on-call CI gate triage for the **SkillUp Academy Invoice & Form Extraction Pipeline** (`skillup-doc-extractor`).

---

## 1. Service Startup & Health Verification

### Local / Server Startup
```bash
pip install -r requirements.txt
python generate_samples.py
gunicorn app:app --bind 0.0.0.0:8000
```

### Health & Baseline Smoke Check
```bash
curl -s http://localhost:8000/health
# Expected: {"mode":"local","service":"skillup-doc-extractor","status":"ok"}

python accuracy_report.py --mode local --min-accuracy 95.0
# Expected exit code: 0 (Known-Template Field Accuracy = 21/21 = 100.0%)
```

---

## 2. 2 AM CI Gate Failure Triage (`--min-accuracy 95.0` Exits `1`)

The release pipeline enforces `python accuracy_report.py --mode local --min-accuracy 95.0`.
* **What passes:** `21/21` (`100.0%`) or a single isolated field hiccup `20/21` (`95.2%`).
* **What blocks:** Two or more field misses (`<= 19/21 = 90.5%`) or any quarantined known-template document (`15/21 = 71.4%`).
* **Not gated:** `holdout_accuracy` (`80.0%`) and `batch_yield` (`57.1%`) are informational and never block CI.

When a build turns red at 2 AM, follow these steps in order:

1. **Reproduce locally and inspect the machine-readable report:**
   ```bash
   python accuracy_report.py --mode local --min-accuracy 95.0
   cat reports/accuracy_report.json
   ```
2. **Identify which of the two failure modes happened in `field_accuracy.per_document`:**
   * **Case A — A known-template document switched from `"validated"` to `"quarantined"` (`matched: 0`):**
     * Check `error_code` and `error_message` on that entry in `reports/accuracy_report.json`.
     * A recent change in `validate_fields.py` or `extraction_schema.py` broke a previously valid academy rule (e.g., tax rate, `SUA-XXXX` regex, or date alignment).
     * **Action:** Do **not** lower `--min-accuracy`. Revert the offending commit (`git revert <sha>`) or fix the broken validation rule before deploying.
   * **Case B — All 4 known-template documents are `"validated"`, but `mismatches` is non-empty (`<= 19/21`):**
     * Inspect `fields` in `reports/accuracy_report.json` for `"matched": false` to see exact `(field, expected, actual)` values.
     * Compare against `git diff HEAD~1` in `extract_documents.py` or `extraction_prompt.py` to see which regex/prompt rule drifted.
     * **Action:** Fix the parser/prompt regression and verify `pytest -q` passes before re-running CI.
3. **Never bypass the gate by editing `samples/ground_truth.json`:**
   * Ground-truth labels are verified against PDF source text in `tests/test_accuracy_report.py`. Altering `ground_truth.json` to match buggy extractor output will fail the test suite.

---

## 3. Operations Quarantine Triage (`quarantine_report.json` / Web Console Part B)

Broken or policy-violating uploads never crash the batch; they are routed to `quarantine_report.json` with an explicit `error_code`, `stage`, and `recommended_action`:

| Error Code | Pipeline Stage | Operational Meaning | Action for SkillUp Academy Staff |
|---|---|---|---|
| `EMPTY_OR_CORRUPT_PDF` | `ingestion` | File is `0` bytes (`empty_invoice.pdf`) or structurally truncated/corrupted (`corrupted_form.pdf`). | Re-export or re-download the PDF from the billing/LMS portal and re-upload. |
| `UNSUPPORTED_FILE_TYPE` | `ingestion` | Non-PDF file dropped into batch folder (e.g., `notes.txt`). | Remove non-PDF notes/spreadsheets from the ingestion folder; convert valid documents to PDF first. |
| `BUSINESS_RULE_VIOLATION` | `field_validation` | PDF parsed, but failed deterministic math, calendar date (`Feb 30`), or `SUA-XXXX` ID format checks. | Open `details` in `quarantine_report.json`, correct the source invoice/form in the LMS/billing system, and re-run. |
| `NON_RETRYABLE_API_ERROR` | `extraction` | Invalid `OPENAI_API_KEY` (`401`) or exhausted billing quota (`insufficient_quota`). | Rotate `OPENAI_API_KEY` in cloud environment variables or switch `SKILLUP_EXTRACTION_MODE=local` temporarily. |

---

## 4. Alert Severity Matrix

* **P1 — Immediate Page (`unhandled_crashes > 0` or `/health != 200`):** An unexpected programming error bypassed error boundaries or the web worker crashed. Inspect stack trace, roll back latest deploy, and add a regression test.
* **P2 — Same-Day Engineering Ticket (`field_accuracy.accuracy_pct < 95.0` in staging):** Extractor regression on known SkillUp templates. Block production promotion until fixed.
* **Normal Operations (`batch_yield` between `50%–95%` with `unhandled_crashes == 0`):** Expected behavior when students or staff upload corrupt/non-PDF files alongside valid documents. Finance/ops clears items via Section 3 above.
