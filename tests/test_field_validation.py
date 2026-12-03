import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from generate_samples import BASE_DIR, generate_all
from validate_fields import (
    evaluate_field_validation,
    main as validate_cli_main,
    validate_extracted_fields,
    validate_pdf_document,
)


def _sample_valid_invoice(**overrides) -> dict:
    record = {
        "doc_type": "invoice",
        "document_id": "INV-2026-1041",
        "issue_date": "2026-11-18",
        "raw_date": "2026-11-18",
        "person_or_org_name": "Ayesha Tariq",
        "student_id": "SUA-8821",
        "course_or_track": "Full-Stack AI Engineering Bootcamp",
        "payment_mode_or_status": "PAID",
        "total_amount": 52500.0,
        "currency": "PKR",
        "line_items": [
            {
                "description": "Full-Stack AI Engineering Bootcamp",
                "quantity": 1,
                "unit_price": 45000.0,
                "line_total": 45000.0,
            },
            {
                "description": "Cloud GPU Sandbox Access",
                "quantity": 1,
                "unit_price": 5000.0,
                "line_total": 5000.0,
            },
        ],
        "missing_or_uncertain_fields": [],
    }
    record.update(overrides)
    return record


def test_main_path_skillup_field_validation(tmp_path: Path):
    generate_all()

    # 1. All 4 SkillUp Academy sample documents pass 100% of business field rules
    report = evaluate_field_validation(mode="local")
    assert report["ok"] is True
    assert report["field_valid_documents"] == 4
    assert report["rule_pass_rate_pct"] == 100.0

    # 2. Single PDF end-to-end validation works and emits audit warning on blank refund Student ID
    refund_outcome = validate_pdf_document(
        BASE_DIR / "samples/forms/frm_rfd_089_misaligned.pdf", mode="local"
    )
    assert refund_outcome["ok"] is True
    assert refund_outcome["doc_type"] == "refund_form"
    assert any("Student ID" in w for w in refund_outcome["warnings"])

    # 3. CLI --json validation mode succeeds on a valid extracted JSON file
    valid_json_file = tmp_path / "valid_invoice.json"
    valid_json_file.write_text(json.dumps(_sample_valid_invoice()), encoding="utf-8")
    exit_code = validate_cli_main(["--json", str(valid_json_file)])
    assert exit_code == 0


def test_failure_paths_domain_rules_and_invalid_inputs(tmp_path: Path):
    # 1. Invalid Student ID pattern (passes string type, fails SUA-XXXX format)
    bad_sid = validate_extracted_fields(_sample_valid_invoice(student_id="STU-8821"))
    assert bad_sid["ok"] is False
    assert any(e["rule"] == "student_id_format" for e in bad_sid["errors"])

    # 2. Impossible calendar date (Feb 30) & raw_date mismatch
    bad_calendar = validate_extracted_fields(
        _sample_valid_invoice(issue_date="2026-02-30", raw_date="2026-02-30")
    )
    assert bad_calendar["ok"] is False
    assert any(e["rule"] == "invalid_calendar_date" for e in bad_calendar["errors"])

    date_swap = validate_extracted_fields(
        _sample_valid_invoice(issue_date="2026-11-25", raw_date="24/11/2026")
    )
    assert date_swap["ok"] is False
    assert any(e["rule"] == "date_mismatch" for e in date_swap["errors"])

    # 3. Line-item math mismatch (2 * 25,000 != 40,000) and total reconciliation mismatch
    bad_math = validate_extracted_fields(
        _sample_valid_invoice(
            total_amount=95000.0,
            line_items=[
                {
                    "description": "Applied Python Cohort",
                    "quantity": 2,
                    "unit_price": 25000.0,
                    "line_total": 40000.0,
                }
            ],
        )
    )
    assert bad_math["ok"] is False
    assert any(e["rule"] == "line_item_math_mismatch" for e in bad_math["errors"])

    bad_total = validate_extracted_fields(_sample_valid_invoice(total_amount=99000.0))
    assert bad_total["ok"] is False
    assert any(e["rule"] == "invoice_total_reconciliation" for e in bad_total["errors"])

    # 4. Enrollment form missing required course_or_track and payment_mode_or_status
    bad_form = validate_extracted_fields(
        {
            "doc_type": "enrollment_form",
            "document_id": "FRM-ENR-304",
            "issue_date": "2026-11-20",
            "raw_date": "2026-11-20",
            "person_or_org_name": "Bilal Ahmed",
            "student_id": "SUA-9012",
            "course_or_track": None,
            "payment_mode_or_status": None,
            "total_amount": None,
            "currency": None,
            "line_items": [],
            "missing_or_uncertain_fields": [
                "course_or_track",
                "payment_mode_or_status",
                "total_amount",
                "currency",
            ],
        }
    )
    assert bad_form["ok"] is False
    rules = {e["rule"] for e in bad_form["errors"]}
    assert "form_requires_course" in rules
    assert "form_requires_option" in rules

    # 5. Null field omitted from missing_or_uncertain_fields audit list
    unflagged_null = validate_extracted_fields(
        _sample_valid_invoice(student_id=None, missing_or_uncertain_fields=[])
    )
    assert unflagged_null["ok"] is False
    assert any(e["rule"] == "unflagged_null_field" for e in unflagged_null["errors"])

    # 6. Unsupported currency & negative amount
    bad_currency = validate_extracted_fields(_sample_valid_invoice(currency="EUR", total_amount=-100.0))
    assert bad_currency["ok"] is False
    currency_rules = {e["rule"] for e in bad_currency["errors"]}
    assert "unsupported_currency" in currency_rules
    assert "amount_out_of_bounds" in currency_rules

    # 7. Empty string, broken JSON, and non-existent PDF handled cleanly without crashing
    empty_res = validate_extracted_fields("   ")
    assert empty_res["ok"] is False
    assert "Empty extraction payload" in empty_res["errors"][0]["message"]

    missing_pdf_res = validate_pdf_document(tmp_path / "does_not_exist.pdf", mode="local")
    assert missing_pdf_res["ok"] is False
    assert missing_pdf_res["stage"] == "extraction"