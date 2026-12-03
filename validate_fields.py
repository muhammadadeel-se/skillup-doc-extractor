import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from extract_documents import DEFAULT_MODEL, _normalize_date, extract_from_pdf
from extraction_schema import validate_extracted_payload
from inspect_samples import BASE_DIR, DEFAULT_MANIFEST

STUDENT_ID_PATTERN = re.compile(r"^SUA-\d{4,6}$")
DOC_ID_PATTERN = re.compile(
    r"^[A-Z]{2,5}-(?:[A-Z]{2,5}-)?(?:\d{4}-)?\d{2,6}(?:-[A-Z0-9]+)?$"
)
SUPPORTED_CURRENCIES = {"PKR", "USD"}
MIN_OPERATING_DATE = date(2024, 1, 1)
MAX_OPERATING_DATE = date(2027, 12, 31)
ACADEMY_TAX_RATE = 0.05
NULLABLE_AUDIT_FIELDS = {
    "student_id",
    "course_or_track",
    "payment_mode_or_status",
    "total_amount",
    "currency",
}
ALL_SCHEMA_FIELDS = {
    "doc_type",
    "document_id",
    "issue_date",
    "raw_date",
    "person_or_org_name",
    "student_id",
    "course_or_track",
    "payment_mode_or_status",
    "total_amount",
    "currency",
    "line_items",
    "missing_or_uncertain_fields",
}


def _add_error(errors: list[dict[str, str]], field: str, rule: str, message: str) -> None:
    errors.append({"field": field, "rule": rule, "message": message})


def validate_extracted_fields(payload: dict | str) -> dict:
    """Validate business & domain rules for SkillUp Academy extracted records."""
    schema_check = validate_extracted_payload(payload)
    if not schema_check["ok"]:
        return {
            "ok": False,
            "checks_run": 1,
            "checks_passed": 0,
            "errors": [
                {
                    "field": "root",
                    "rule": "base_schema",
                    "message": schema_check["error"],
                }
            ],
            "warnings": [],
        }

    data = schema_check["data"]
    errors: list[dict[str, str]] = []
    warnings: list[str] = []
    checks_run = 0

    # 1. Document ID format check
    checks_run += 1
    doc_id = data["document_id"].strip()
    if not DOC_ID_PATTERN.match(doc_id):
        _add_error(
            errors,
            "document_id",
            "document_id_format",
            f"Invalid SkillUp document ID '{doc_id}'; expected academy prefix and reference number (e.g., INV-2026-1041 or ENR-304).",
        )

    # 2. Real calendar date, operating window, and raw_date -> issue_date consistency
    checks_run += 1
    try:
        parsed_issue = date.fromisoformat(data["issue_date"])
        if not (MIN_OPERATING_DATE <= parsed_issue <= MAX_OPERATING_DATE):
            _add_error(
                errors,
                "issue_date",
                "date_out_of_range",
                f"Issue date '{data['issue_date']}' falls outside SkillUp Academy operating window ({MIN_OPERATING_DATE} to {MAX_OPERATING_DATE}).",
            )
        normalized_raw = _normalize_date(data["raw_date"])
        if re.match(r"^\d{4}-\d{2}-\d{2}$", normalized_raw) and normalized_raw != data["issue_date"]:
            _add_error(
                errors,
                "issue_date",
                "date_mismatch",
                f"Normalized issue_date '{data['issue_date']}' does not match raw_date '{data['raw_date']}' ({normalized_raw}).",
            )
    except ValueError:
        _add_error(
            errors,
            "issue_date",
            "invalid_calendar_date",
            f"Issue date '{data['issue_date']}' is not a valid calendar date.",
        )

    # 3. Student ID pattern check (when provided)
    checks_run += 1
    student_id = data["student_id"]
    if student_id is not None and not STUDENT_ID_PATTERN.match(student_id.strip()):
        _add_error(
            errors,
            "student_id",
            "student_id_format",
            f"Invalid Student ID '{student_id}'; expected format 'SUA-XXXX' (4 to 6 digits).",
        )

    # 4. Currency & monetary bounds check
    checks_run += 1
    total_amount = data["total_amount"]
    currency = data["currency"]
    if total_amount is not None:
        if total_amount < 0 or total_amount > 10_000_000:
            _add_error(
                errors,
                "total_amount",
                "amount_out_of_bounds",
                f"Total amount {total_amount} must be between 0 and 10,000,000.",
            )
        if currency is None or currency.strip().upper() not in SUPPORTED_CURRENCIES:
            _add_error(
                errors,
                "currency",
                "unsupported_currency",
                f"Currency '{currency}' is invalid or missing for non-null total_amount {total_amount}; expected one of {sorted(SUPPORTED_CURRENCIES)}.",
            )
    elif currency is not None:
        _add_error(
            errors,
            "currency",
            "dangling_currency",
            f"Currency '{currency}' cannot be set when total_amount is null.",
        )

    # 5. Audit trail consistency in missing_or_uncertain_fields
    checks_run += 1
    flagged_missing = set(data["missing_or_uncertain_fields"])
    unknown_flags = sorted(flagged_missing - ALL_SCHEMA_FIELDS)
    if unknown_flags:
        _add_error(
            errors,
            "missing_or_uncertain_fields",
            "unknown_audit_field",
            f"Unknown field names in missing_or_uncertain_fields: {unknown_flags}.",
        )
    for field_name in sorted(NULLABLE_AUDIT_FIELDS):
        if data[field_name] is None and field_name not in flagged_missing:
            _add_error(
                errors,
                "missing_or_uncertain_fields",
                "unflagged_null_field",
                f"Field '{field_name}' is null but was not recorded in missing_or_uncertain_fields.",
            )

    # 6. Document-type-specific business rules
    doc_type = data["doc_type"]
    line_items = data["line_items"]

    if doc_type == "invoice":
        checks_run += 1
        if not line_items:
            _add_error(
                errors,
                "line_items",
                "invoice_requires_line_items",
                "Invoices must include at least one itemized line item.",
            )
        if total_amount is None:
            _add_error(
                errors,
                "total_amount",
                "invoice_requires_total",
                "Invoices must include a numeric total_amount.",
            )

        # 7. Line-item math & subtotal/tax/corporate-discount reconciliation
        checks_run += 1
        subtotal = 0.0
        line_math_ok = True
        for idx, item in enumerate(line_items):
            unit_price = item["unit_price"]
            line_total = item["line_total"]
            qty = item["quantity"]
            if unit_price is None or line_total is None:
                _add_error(
                    errors,
                    f"line_items[{idx}]",
                    "incomplete_line_item_pricing",
                    f"Line item '{item['description']}' is missing unit_price or line_total.",
                )
                line_math_ok = False
                continue
            if unit_price < 0 or line_total < 0:
                _add_error(
                    errors,
                    f"line_items[{idx}]",
                    "negative_line_item_amount",
                    f"Line item '{item['description']}' cannot have negative pricing.",
                )
                line_math_ok = False
                continue

            expected_line_total = round(qty * unit_price, 2)
            if abs(expected_line_total - line_total) > 0.01:
                _add_error(
                    errors,
                    f"line_items[{idx}].line_total",
                    "line_item_math_mismatch",
                    f"Line item '{item['description']}': quantity ({qty}) * unit_price ({unit_price}) = {expected_line_total}, but got line_total {line_total}.",
                )
                line_math_ok = False
            subtotal = round(subtotal + line_total, 2)

        if line_items and line_math_ok and total_amount is not None:
            expected_taxed_total = round(subtotal * (1 + ACADEMY_TAX_RATE), 2)
            matches_exempt = abs(total_amount - subtotal) <= 0.01
            matches_taxed = abs(total_amount - expected_taxed_total) <= 0.01
            matches_discounted_corporate = student_id is None and 0 < total_amount < subtotal
            if not (matches_exempt or matches_taxed or matches_discounted_corporate):
                _add_error(
                    errors,
                    "total_amount",
                    "invoice_total_reconciliation",
                    f"Invoice total_amount ({total_amount}) does not match line-item subtotal ({subtotal}) or 5% tax-inclusive total ({expected_taxed_total}).",
                )

        if student_id is None:
            warnings.append("Corporate or unlinked invoice: student_id is null (flagged for B2B billing).")

    elif doc_type in {"enrollment_form", "refund_form"}:
        checks_run += 1
        if not data["course_or_track"] or not data["course_or_track"].strip():
            _add_error(
                errors,
                "course_or_track",
                "form_requires_course",
                f"'{doc_type}' must specify a non-empty course_or_track.",
            )
        if not data["payment_mode_or_status"] or not data["payment_mode_or_status"].strip():
            _add_error(
                errors,
                "payment_mode_or_status",
                "form_requires_option",
                f"'{doc_type}' must specify a selected payment mode or deferral/refund option.",
            )
        if doc_type == "refund_form" and student_id is None:
            warnings.append("Refund/deferral form submitted without Student ID: queued for manual student lookup.")

    failed_fields = {err["field"].split(".")[0].split("[")[0] for err in errors}
    checks_passed = max(0, checks_run - len(failed_fields))

    return {
        "ok": len(errors) == 0,
        "doc_type": doc_type,
        "document_id": doc_id,
        "checks_run": checks_run,
        "checks_passed": checks_passed,
        "errors": errors,
        "warnings": warnings,
        "data": data,
    }


def validate_pdf_document(
    file_path: str | Path, mode: str = "auto", model: str = DEFAULT_MODEL
) -> dict:
    """Run end-to-end PDF inspection, structured extraction, and business field validation."""
    extracted = extract_from_pdf(file_path, mode=mode, model=model, validate_business_rules=False)
    if not extracted["ok"]:
        return {
            "ok": False,
            "file": str(file_path),
            "stage": "extraction",
            "errors": [{"field": "file", "rule": "pdf_extraction", "message": extracted["error"]}],
            "warnings": [],
        }

    validation = validate_extracted_fields(extracted["data"])
    validation["file"] = str(file_path)
    validation["mode"] = extracted["mode"]
    validation["stage"] = "field_validation"
    return validation


def evaluate_field_validation(
    manifest_path: Path = DEFAULT_MANIFEST, mode: str = "auto", model: str = DEFAULT_MODEL
) -> dict:
    """Evaluate business field validation across all SkillUp Academy ground-truth documents."""
    if not manifest_path.exists():
        return {
            "ok": False,
            "error": f"Manifest not found at '{manifest_path}'. Run 'python generate_samples.py' first.",
        }

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    docs_valid = 0
    total_checks = 0
    passed_checks = 0
    results = []

    for entry in manifest:
        pdf_path = BASE_DIR / entry["file"]
        outcome = validate_pdf_document(pdf_path, mode=mode, model=model)
        total_checks += outcome.get("checks_run", 0)
        passed_checks += outcome.get("checks_passed", 0)
        if outcome["ok"]:
            docs_valid += 1
        results.append(
            {
                "file": entry["file"],
                "ok": outcome["ok"],
                "doc_type": outcome.get("doc_type", "unknown"),
                "checks": f"{outcome.get('checks_passed', 0)}/{outcome.get('checks_run', 0)}",
                "errors": outcome.get("errors", []),
                "warnings": outcome.get("warnings", []),
            }
        )

    pass_rate = round((passed_checks / total_checks) * 100, 1) if total_checks else 0.0
    return {
        "ok": True,
        "documents_evaluated": len(manifest),
        "field_valid_documents": docs_valid,
        "rule_pass_rate_pct": pass_rate,
        "checks_passed": f"{passed_checks}/{total_checks}",
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate business & domain fields for SkillUp Academy invoices and forms."
    )
    parser.add_argument("file", nargs="?", help="Optional path to a PDF file to extract and validate.")
    parser.add_argument(
        "--json",
        dest="json_file",
        help="Optional path to an already-extracted JSON file to validate directly.",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "openai", "local"],
        default="auto",
        help="Extraction backend when validating PDFs: 'openai', 'local', or 'auto'.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model name when using openai mode.")
    args = parser.parse_args(argv)

    if args.json_file:
        json_path = Path(args.json_file)
        if not json_path.exists():
            print(f"[ERROR] JSON file not found: '{json_path}'")
            return 1
        raw_text = json_path.read_text(encoding="utf-8")
        outcome = validate_extracted_fields(raw_text)
        if not outcome["ok"]:
            print(f"[INVALID] {len(outcome['errors'])} field validation error(s):")
            for err in outcome["errors"]:
                print(f"  - {err['field']} ({err['rule']}): {err['message']}")
            return 1
        print(
            f"[VALID] {outcome['doc_type']} ({outcome['document_id']}) passed "
            f"{outcome['checks_passed']}/{outcome['checks_run']} field rules."
        )
        for warn in outcome["warnings"]:
            print(f"  [WARN] {warn}")
        return 0

    if args.file:
        outcome = validate_pdf_document(args.file, mode=args.mode, model=args.model)
        if not outcome["ok"]:
            print(f"[INVALID] {args.file}:")
            for err in outcome["errors"]:
                print(f"  - {err['field']} ({err['rule']}): {err['message']}")
            return 1
        print(
            f"[VALID] {args.file} | type={outcome['doc_type']} "
            f"| rules={outcome['checks_passed']}/{outcome['checks_run']}"
        )
        for warn in outcome["warnings"]:
            print(f"  [WARN] {warn}")
        return 0

    report = evaluate_field_validation(mode=args.mode, model=args.model)
    if not report["ok"]:
        print(f"[ERROR] {report['error']}")
        return 1

    print("=== SkillUp Academy Field Validation Report ===")
    print(f"Field-valid docs : {report['field_valid_documents']}/{report['documents_evaluated']}")
    print(f"Rule pass rate   : {report['rule_pass_rate_pct']}% ({report['checks_passed']})")
    print("-" * 52)
    for item in report["results"]:
        if item["ok"]:
            print(f"[OK]   {item['file']} | type={item['doc_type']} | rules={item['checks']}")
            for warn in item["warnings"]:
                print(f"       [WARN] {warn}")
        else:
            print(f"[FAIL] {item['file']} | {item['errors'][0]['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())