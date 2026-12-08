# SkillUp Academy — Extraction Accuracy & Operational Yield Report

- **Generated (UTC):** `2026-12-08T08:43:24Z`
- **Extraction Mode:** `local`
- **Ground-Truth Manifest:** `samples/ground_truth.json`

## 1. Executive Headline Metrics (Strictly Separated)

Extraction quality and operational batch throughput measure different things and are reported separately:

| Audience | Metric | Measured Result | Meaning |
|---|---|---|---|
| **Extraction Quality (ML / Product)** | **Ground-Truth Field Accuracy** | **`0/21` (`0.0%`)** | Exact field matches across `4` ground-truth academy documents (quarantined ground-truth docs score `0` in the denominator) |
| **Operations Health (Finance / Ops)** | **Operational Batch Yield** | **`0 / 7` (`0.0%`)** | Clean records exported (`0`) vs. broken/unsupported files quarantined (`7`) across `samples` with `0` crashes |

## 2. Per-Document Ground-Truth Accuracy

| Document | Type | Pipeline Status | Matched Fields | Accuracy | Mismatches / Quarantine Reason |
|---|---|---|---|---|---|
| `samples/invoices/inv_2026_1041_clean.pdf` | `invoice` | `quarantined` | `0/6` | `0.0%` | EMPTY_OR_CORRUPT_PDF: Corrupted or truncated PDF 'inv_2026_1041_clean.pdf': Broken xref table |
| `samples/invoices/inv_2026_1098_overlapping.pdf` | `invoice` | `quarantined` | `0/5` | `0.0%` | EMPTY_OR_CORRUPT_PDF: Corrupted or truncated PDF 'inv_2026_1098_overlapping.pdf': Broken xref table |
| `samples/forms/frm_enr_304_standard.pdf` | `enrollment_form` | `quarantined` | `0/5` | `0.0%` | EMPTY_OR_CORRUPT_PDF: Corrupted or truncated PDF 'frm_enr_304_standard.pdf': Broken xref table |
| `samples/forms/frm_rfd_089_misaligned.pdf` | `refund_form` | `quarantined` | `0/5` | `0.0%` | EMPTY_OR_CORRUPT_PDF: Corrupted or truncated PDF 'frm_rfd_089_misaligned.pdf': Broken xref table |

## 3. Per-Field Accuracy Breakdown

| Canonical Field | Matched | Expected | Accuracy |
|---|---|---|---|
| `document_id` | `0` | `4` | `0.0%` |
| `date` | `0` | `4` | `0.0%` |
| `person_name` | `0` | `4` | `0.0%` |
| `student_id` | `0` | `2` | `0.0%` |
| `total_amount` | `0` | `2` | `0.0%` |
| `currency` | `0` | `2` | `0.0%` |
| `track` | `0` | `1` | `0.0%` |
| `payment_mode` | `0` | `1` | `0.0%` |
| `amount_paid` | `0` | `1` | `0.0%` |

## 4. Per-Document-Type Accuracy Breakdown

| Document Type | Validated Docs | Matched Fields | Accuracy |
|---|---|---|---|
| `invoice` | `0/2` | `0/11` | `0.0%` |
| `enrollment_form` | `0/1` | `0/5` | `0.0%` |
| `refund_form` | `0/1` | `0/5` | `0.0%` |

## 5. Operational Batch Yield & Quarantine Breakdown (Operations Metric)

- **Batch Directory Scanned:** `samples`
- **Total Files Scanned:** `7`
- **Validated Records Exported:** `0`
- **Quarantined Files:** `7`
- **Unhandled Crashes:** `0`
- **Operational Batch Yield:** `0 / 7` (`0.0%`)
- **Quarantine Error Breakdown:** `{"EMPTY_OR_CORRUPT_PDF": 6, "UNSUPPORTED_FILE_TYPE": 1}`

## 6. Worked Example: Quarantined Ground-Truth Document Arithmetic (No Survivorship Bias)

If a ground-truth document fails validation and gets quarantined, its expected fields remain in the denominator and contribute `0` to the numerator rather than disappearing from the tally. Running `compute_quarantine_worked_example` directly against the manifest produces:

- **Simulated Quarantined Document:** `samples/invoices/inv_2026_1041_clean.pdf` (`6` expected fields)
- **Baseline Ground-Truth Field Accuracy:** `0 / 21` (`0.0%`)
- **After Quarantining `samples/invoices/inv_2026_1041_clean.pdf` (`0 / 6`):** `(0 - 6) / 21 = 0 / 21 (0.0%)`
