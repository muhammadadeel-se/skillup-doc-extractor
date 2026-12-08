# SkillUp Academy — Extraction Accuracy, Holdout & Operational Yield Report

- **Generated (UTC):** `2026-12-08T10:02:04Z`
- **Extraction Mode:** `local`
- **Regression Baseline Manifest:** `samples/ground_truth.json`
- **Unseen Holdout Manifest:** `holdout/holdout_ground_truth.json`

## 1. Executive Headline Metrics (Strictly Separated)

Known-template regression accuracy, unseen-layout holdout generalization, and operational batch yield measure distinct things and are reported separately:

| Audience | Metric | Measured Result | Meaning |
|---|---|---|---|
| **Regression Gate (ML / Engineering)** | **Known-Template Field Accuracy** | **`17/21` (`81.0%`)** | Exact field matches across `4` known SkillUp academy templates (quarantined ground-truth docs score `0` in the denominator) |
| **Generalization Benchmark (ML / Product)** | **Unseen Holdout Field Accuracy** | **`4/5` (`80.0%`)** | Evaluates an unseen corporate invoice layout (`Client: TechVista Solutions (Pvt.) Ltd.`) that the extractor was never tuned for; `person_name` misses while all `4` invoice ID, date, amount, and currency fields succeed |
| **Operations Health (Finance / Ops)** | **Operational Batch Yield** | **`3 / 7` (`42.9%`)** | Clean records exported (`3`) vs. broken/unsupported files quarantined (`4`) across `samples` with `0` crashes |

## 2. Per-Document Known-Template Regression Baseline

| Document | Type | Pipeline Status | Matched Fields | Accuracy | Mismatches / Quarantine Reason |
|---|---|---|---|---|---|
| `samples/invoices/inv_2026_1041_clean.pdf` | `invoice` | `validated` | `6/6` | `100.0%` | None |
| `samples/invoices/inv_2026_1098_overlapping.pdf` | `invoice` | `validated` | `5/5` | `100.0%` | None |
| `samples/forms/frm_enr_304_standard.pdf` | `enrollment_form` | `validated` | `6/6` | `100.0%` | None |
| `samples/forms/frm_rfd_089_misaligned.pdf` | `refund_form` | `quarantined` | `0/4` | `0.0%` | BUSINESS_RULE_VIOLATION: Document failed 1 business rule(s): payment_mode_or_status (form_requires_option): 'refund_form' must specify a selected payment mode or deferral/refund option. |

## 3. Per-Field Accuracy Breakdown (Known-Template Baseline)

| Canonical Field | Matched | Expected | Accuracy |
|---|---|---|---|
| `document_id` | `3` | `4` | `75.0%` |
| `date` | `3` | `4` | `75.0%` |
| `person_name` | `3` | `4` | `75.0%` |
| `student_id` | `2` | `2` | `100.0%` |
| `total_amount` | `2` | `2` | `100.0%` |
| `currency` | `2` | `2` | `100.0%` |
| `track` | `1` | `2` | `50.0%` |
| `payment_mode` | `1` | `1` | `100.0%` |

## 4. Per-Document-Type Accuracy Breakdown (Known-Template Baseline)

| Document Type | Validated Docs | Matched Fields | Accuracy |
|---|---|---|---|
| `invoice` | `2/2` | `11/11` | `100.0%` |
| `enrollment_form` | `1/1` | `6/6` | `100.0%` |
| `refund_form` | `0/1` | `0/4` | `0.0%` |

## 5. Unseen Holdout Evaluation & Live Field Mismatch Diagnosis

The holdout set tests an unseen Pakistani corporate invoice layout (`holdout/inv_2026_1142_corporate_holdout.pdf`) containing parenthesized legal suffixes (`Client: TechVista Solutions (Pvt.) Ltd.`) that the extractor was not tuned for, demonstrating real field-level mismatch tracking without blending it into the regression baseline:

| Document | Type | Pipeline Status | Matched Fields | Accuracy | Mismatched Fields |
|---|---|---|---|---|---|
| `holdout/inv_2026_1142_corporate_holdout.pdf` | `invoice` | `validated` | `4/5` | `80.0%` | `person_name` |

| Document | Failing Field | Expected (Ground Truth) | Actual (Extracted) | Diagnosis |
|---|---|---|---|---|
| `holdout/inv_2026_1142_corporate_holdout.pdf` | `person_name` | `TechVista Solutions (Pvt.) Ltd.` | `Unknown` | Unseen corporate layout: parenthesized legal suffix `(Pvt.) Ltd.` on the `Client:` line broke the `(Student ID: ...)` boundary regex and triggered fallback `Unknown` |

## 6. Operational Batch Yield & Quarantine Breakdown (Operations Metric)

- **Batch Directory Scanned:** `samples`
- **Total Files Scanned:** `7`
- **Validated Records Exported:** `3`
- **Quarantined Files:** `4`
- **Unhandled Crashes:** `0`
- **Operational Batch Yield:** `3 / 7` (`42.9%`)
- **Quarantine Error Breakdown:** `{"BUSINESS_RULE_VIOLATION": 1, "EMPTY_OR_CORRUPT_PDF": 2, "UNSUPPORTED_FILE_TYPE": 1}`

## 7. Worked Example: Quarantined Ground-Truth Document Arithmetic (No Survivorship Bias)

If a ground-truth document fails validation and gets quarantined, its expected fields remain in the denominator and contribute `0` to the numerator rather than disappearing from the tally. Running `compute_quarantine_worked_example` directly against the manifest produces:

- **Simulated Quarantined Document:** `samples/invoices/inv_2026_1041_clean.pdf` (`6` expected fields)
- **Baseline Ground-Truth Field Accuracy:** `17 / 21` (`81.0%`)
- **After Quarantining `samples/invoices/inv_2026_1041_clean.pdf` (`0 / 6`):** `(17 - 6) / 21 = 11 / 21 (52.4%)`
