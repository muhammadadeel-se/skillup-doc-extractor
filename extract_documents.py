import argparse
import json
import os
import re
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from extraction_prompt import build_extraction_messages
from extraction_schema import (
    SKILLUP_EXTRACTION_SCHEMA,
    export_schema_file,
    validate_extracted_payload,
)
from inspect_samples import BASE_DIR, DEFAULT_MANIFEST, inspect_document

DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_MAX_RETRIES = 2


def _normalize_date(raw_date: str) -> str:
    """Convert YYYY-MM-DD, DD/MM/YYYY, or 'Nov 22, 2026' strings into ISO YYYY-MM-DD."""
    cleaned = raw_date.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return cleaned


def _parse_amount(raw_num: str) -> float:
    return float(raw_num.replace(",", "").strip())


def extract_with_local_baseline(document_text: str) -> dict:
    """Deterministic schema-conforming extractor for offline verification without an API key."""
    text = document_text.strip()
    if not text:
        return {"ok": False, "error": "Empty document text provided to local extractor."}

    lower = text.lower()
    if "enrollment form" in lower:
        doc_type = "enrollment_form"
    elif "refund request" in lower or "deferral" in lower:
        doc_type = "refund_form"
    else:
        doc_type = "invoice"

    id_match = re.search(r"(?:Invoice No|Ref#|Form ID|Ticket Ref):\s*([A-Z0-9-]+)", text)
    document_id = id_match.group(1) if id_match else "UNKNOWN-ID"

    date_match = re.search(
        r"(?:Issue Date|Date|Submission Date|Filed On):\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}|[A-Za-z]{3,9}\s+\d{1,2},\s+\d{4})",
        text,
    )
    raw_date = date_match.group(1) if date_match else "1970-01-01"
    issue_date = _normalize_date(raw_date)

    name_match = re.search(
        r"(?:Billed To|Client|Full Name|Student Name):\s*([^\n(]+?)(?:\s*\(Student ID:|\s*$)",
        text,
        re.MULTILINE,
    )
    person_name = name_match.group(1).strip() if name_match else "Unknown"

    sid_match = re.search(r"Student ID:\s*(SUA-\d+)", text)
    student_id = sid_match.group(1) if sid_match else None

    checkbox_match = re.search(r"\[X\]\s*([^\[\n]+)", text)
    status_match = re.search(r"Payment Status:\s*([A-Z_]+)", text)
    if checkbox_match:
        payment_mode_or_status = checkbox_match.group(1).strip()
    elif status_match:
        payment_mode_or_status = status_match.group(1).strip()
    else:
        payment_mode_or_status = None

    line_items: list[dict] = []
    course_or_track: str | None = None

    if doc_type == "invoice":
        std_rows = re.findall(
            r"^([A-Za-z][^\n]+?)\s+(\d+)\s+([\d,]+\.\d{2})$", text, re.MULTILINE
        )
        corp_rows = re.findall(
            r"^([A-Za-z][^\n:]+?)\s*([\d,]{4,}(?:\.\d{2})?)\s*(\d{1,3})\s*([\d,]{4,}(?:\.\d{2})?)$",
            text,
            re.MULTILINE,
        )
        if std_rows:
            for desc, qty_s, amt_s in std_rows:
                amt = _parse_amount(amt_s)
                qty = int(qty_s)
                line_items.append(
                    {
                        "description": desc.strip(),
                        "quantity": qty,
                        "unit_price": round(amt / qty, 2),
                        "line_total": amt,
                    }
                )
        elif corp_rows:
            for desc, unit_s, seats_s, total_s in corp_rows:
                unit_val = _parse_amount(unit_s)
                seats_val = int(seats_s)
                total_val = _parse_amount(total_s)
                if abs(round(unit_val * seats_val, 2) - total_val) <= 0.01:
                    line_items.append(
                        {
                            "description": desc.strip(),
                            "quantity": seats_val,
                            "unit_price": unit_val,
                            "line_total": total_val,
                        }
                    )
        if line_items:
            course_or_track = line_items[0]["description"]
    else:
        track_match = re.search(r"(?:Selected Track|Enrolled Course):\s*([^\n]+)", text)
        course_or_track = track_match.group(1).strip() if track_match else None

    total_match = re.search(
        r"(?:Total Due:|Grand Total \(Exempt\):|Amount Paid:)\s*(?:PKR\s*)?([\d,]+(?:\.\d{2})?)",
        text,
    )
    total_amount = _parse_amount(total_match.group(1)) if total_match else None
    currency = "PKR" if total_amount is not None and "PKR" in text else None

    missing_fields = [
        key
        for key, val in (
            ("student_id", student_id),
            ("course_or_track", course_or_track),
            ("payment_mode_or_status", payment_mode_or_status),
            ("total_amount", total_amount),
            ("currency", currency),
        )
        if val is None
    ]

    candidate = {
        "doc_type": doc_type,
        "document_id": document_id,
        "issue_date": issue_date,
        "raw_date": raw_date,
        "person_or_org_name": person_name,
        "student_id": student_id,
        "course_or_track": course_or_track,
        "payment_mode_or_status": payment_mode_or_status,
        "total_amount": total_amount,
        "currency": currency,
        "line_items": line_items,
        "missing_or_uncertain_fields": missing_fields,
    }
    return validate_extracted_payload(candidate)


def _format_repair_context(raw_output: str, validation_error: str) -> str:
    """Keep JSON intact as a minimal snippet (isolating nested list elements); truncate non-JSON text."""
    stripped = raw_output.strip()
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        compact = " ".join(stripped.split())
        if len(compact) <= 200:
            return compact
        return compact[:200].rsplit(" ", 1)[0] + "..."

    if isinstance(parsed, dict):
        field_match = re.search(r"Schema validation failed at '([^']+)'", validation_error)
        if field_match:
            parts = field_match.group(1).split(".")
            top_field = parts[0]
            if top_field in parsed:
                val = parsed[top_field]
                if len(parts) >= 2 and isinstance(val, list) and parts[1].isdigit():
                    idx = int(parts[1])
                    if 0 <= idx < len(val):
                        elem = val[idx]
                        if isinstance(elem, dict):
                            elem = {
                                k: (v[:120] + "..." if isinstance(v, str) and len(v) > 120 else v)
                                for k, v in elem.items()
                            }
                        return json.dumps({f"{top_field}[{idx}]": elem})
                if isinstance(val, str) and len(val) > 120:
                    val = val[:120] + "..."
                return json.dumps({top_field: val})
            return json.dumps({"failing_field": top_field, "present_keys": list(parsed.keys())})

    compact_json = json.dumps(parsed)
    return compact_json if len(compact_json) <= 200 else json.dumps({"type": type(parsed).__name__})


def extract_with_validation_loop(
    document_text: str,
    model_fn: Callable[[list[dict[str, str]]], str],
    max_retries: int = DEFAULT_MAX_RETRIES,
) -> dict:
    """Call model_fn, parse & validate JSON, and re-prompt with intact JSON snippet or truncated prose."""
    try:
        base_messages = build_extraction_messages(document_text)
    except ValueError as exc:
        return {"ok": False, "attempts": 0, "error": str(exc)}

    active_messages = list(base_messages)
    last_error = "Unknown validation error"

    for attempt in range(1, max_retries + 2):
        raw_output = model_fn(active_messages)
        validated = validate_extracted_payload(raw_output)
        if validated["ok"]:
            return {
                "ok": True,
                "attempts": attempt,
                "data": validated["data"],
            }

        last_error = validated["error"]
        if attempt <= max_retries:
            repair_snippet = _format_repair_context(raw_output, last_error)
            active_messages = [
                base_messages[0],
                base_messages[1],
                {"role": "assistant", "content": repair_snippet},
                {
                    "role": "user",
                    "content": (
                        "Return ONLY valid JSON matching the schema above. "
                        f"Fix this exact validation error: {last_error}. "
                        "Do not include markdown or prose."
                    ),
                },
            ]

    return {
        "ok": False,
        "attempts": max_retries + 1,
        "error": (
            f"Extraction failed after {max_retries + 1} attempts ({last_error}). "
            "Verify the source PDF text is readable and not a scanned image, or retry with a stronger model."
        ),
    }


def extract_with_openai(
    document_text: str, model: str = DEFAULT_MODEL, max_retries: int = DEFAULT_MAX_RETRIES
) -> dict:
    """Call OpenAI Structured Outputs with transient API retry and schema validation repair."""
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        return {
            "ok": False,
            "error": "API_AUTH_ERROR: OPENAI_API_KEY is not set. Export OPENAI_API_KEY or run with '--mode local'.",
        }

    from openai import (
        APIConnectionError,
        APITimeoutError,
        AuthenticationError,
        BadRequestError,
        InternalServerError,
        OpenAI,
        OpenAIError,
        RateLimitError,
    )
    from error_handler import (
        NonRetryablePipelineError,
        TransientPipelineError,
        run_with_transient_retry,
    )

    client = OpenAI(api_key=api_key, timeout=30.0, max_retries=0)

    def _call_openai(msgs: list[dict[str, str]]) -> str:
        def _single_request() -> str:
            try:
                response = client.chat.completions.create(
                    model=model,
                    temperature=0,
                    messages=msgs,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {
                            "name": "skillup_document_extraction",
                            "strict": True,
                            "schema": SKILLUP_EXTRACTION_SCHEMA,
                        },
                    },
                )
            except AuthenticationError as exc:
                raise NonRetryablePipelineError(
                    "API_AUTH_ERROR", f"OpenAI authentication failed (401): {exc}"
                ) from exc
            except BadRequestError as exc:
                raise NonRetryablePipelineError(
                    "SCHEMA_VALIDATION_ERROR", f"OpenAI rejected request payload (400): {exc}"
                ) from exc
            except RateLimitError as exc:
                err_code = str(getattr(exc, "code", "") or "").lower()
                err_text = str(exc).lower()
                if (
                    "insufficient_quota" in err_code
                    or "credit_balance_exhausted" in err_text
                    or "insufficient_quota" in err_text
                ):
                    raise NonRetryablePipelineError(
                        "API_QUOTA_EXCEEDED", f"OpenAI quota or spend limit exceeded: {exc}"
                    ) from exc
                raise TransientPipelineError(f"RateLimitError (429): {exc}") from exc
            except (APITimeoutError, APIConnectionError, InternalServerError) as exc:
                raise TransientPipelineError(f"{type(exc).__name__}: {exc}") from exc
            except OpenAIError as exc:
                raise NonRetryablePipelineError(
                    "API_AUTH_ERROR", f"OpenAI API error: {exc}"
                ) from exc

            message = response.choices[0].message
            if getattr(message, "refusal", None):
                raise NonRetryablePipelineError(
                    "SCHEMA_VALIDATION_ERROR",
                    f"Model refused extraction request: {message.refusal}",
                )
            return message.content or ""

        ok, result, _ = run_with_transient_retry(_single_request, max_retries=max_retries)
        if not ok:
            err_dict = (
                result
                if isinstance(result, dict)
                else {"code": "API_TRANSIENT_ERROR", "message": str(result)}
            )
            raise RuntimeError(f"{err_dict['code']}: {err_dict['message']}")
        return str(result)

    try:
        return extract_with_validation_loop(
            document_text, model_fn=_call_openai, max_retries=max_retries
        )
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc)}


def extract_from_pdf(
    file_path: str | Path,
    mode: str = "auto",
    model: str = DEFAULT_MODEL,
    validate_business_rules: bool = True,
) -> dict:
    """Safely inspect a PDF via Task 1's loader, extract JSON, and enforce domain field rules."""
    if mode not in {"auto", "openai", "local"}:
        return {
            "ok": False,
            "file": str(file_path),
            "error": f"Invalid extraction mode '{mode}'. Choose from: auto, openai, local.",
        }

    inspected = inspect_document(file_path)
    if not inspected["ok"]:
        return {"ok": False, "file": str(file_path), "error": inspected["error"]}

    active_mode = mode
    if mode == "auto":
        active_mode = "openai" if os.environ.get("OPENAI_API_KEY", "").strip() else "local"

    if active_mode == "openai":
        extracted = extract_with_openai(inspected["text"], model=model)
    else:
        extracted = extract_with_local_baseline(inspected["text"])

    if not extracted["ok"]:
        return {"ok": False, "file": str(file_path), "mode": active_mode, "error": extracted["error"]}

    if validate_business_rules:
        from validate_fields import validate_extracted_fields

        field_report = validate_extracted_fields(extracted["data"])
        if not field_report["ok"]:
            first_err = field_report["errors"][0]
            return {
                "ok": False,
                "file": str(file_path),
                "mode": active_mode,
                "error": f"Field validation failed at '{first_err['field']}': {first_err['message']}",
            }

    return {
        "ok": True,
        "file": str(file_path),
        "mode": active_mode,
        "attempts": extracted.get("attempts", 1),
        "data": extracted["data"],
    }


def _compare_to_ground_truth(extracted: dict, expected: dict) -> tuple[int, int, list[str]]:
    """Compare schema-validated output against Task 1 ground_truth.json expected values."""
    checks: list[tuple[str, bool]] = []

    if "invoice_number" in expected:
        checks.append(("document_id", extracted["document_id"] == expected["invoice_number"]))
    if "form_id" in expected:
        checks.append(("document_id", extracted["document_id"] == expected["form_id"]))
    if "date" in expected:
        checks.append(
            (
                "date",
                extracted["raw_date"] == expected["date"]
                and extracted["issue_date"] == _normalize_date(expected["date"]),
            )
        )
    if "person_name" in expected:
        checks.append(("person_name", extracted["person_or_org_name"] == expected["person_name"]))
    if "student_id" in expected:
        checks.append(("student_id", extracted["student_id"] == expected["student_id"]))
    if "total_amount" in expected:
        checks.append(("total_amount", extracted["total_amount"] == _parse_amount(expected["total_amount"])))
    if "amount_paid" in expected:
        checks.append(("amount_paid", extracted["total_amount"] == _parse_amount(expected["amount_paid"])))
    if "currency" in expected:
        checks.append(("currency", extracted["currency"] == expected["currency"]))
    if "track" in expected:
        checks.append(("track", extracted["course_or_track"] == expected["track"]))
    if "payment_mode" in expected:
        checks.append(("payment_mode", extracted["payment_mode_or_status"] == expected["payment_mode"]))

    passed = sum(1 for _, ok in checks if ok)
    mismatches = [name for name, ok in checks if not ok]
    return passed, len(checks), mismatches


def evaluate_extraction(
    manifest_path: Path = DEFAULT_MANIFEST, mode: str = "auto", model: str = DEFAULT_MODEL
) -> dict:
    """Run extraction across all SkillUp Academy ground-truth samples and measure field accuracy."""
    if not manifest_path.exists():
        return {
            "ok": False,
            "error": f"Manifest not found at '{manifest_path}'. Run 'python generate_samples.py' first.",
        }

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    total_fields = 0
    matched_fields = 0
    docs_schema_valid = 0
    results = []

    for entry in manifest:
        pdf_path = BASE_DIR / entry["file"]
        res = extract_from_pdf(pdf_path, mode=mode, model=model)
        if not res["ok"]:
            results.append(
                {
                    "file": entry["file"],
                    "ok": False,
                    "error": res["error"],
                    "matched": "0/0",
                    "mismatches": ["extraction_failed"],
                }
            )
            continue

        docs_schema_valid += 1
        passed, count, mismatches = _compare_to_ground_truth(res["data"], entry["expected"])
        total_fields += count
        matched_fields += passed
        results.append(
            {
                "file": entry["file"],
                "ok": True,
                "mode": res["mode"],
                "doc_type": res["data"]["doc_type"],
                "matched": f"{passed}/{count}",
                "mismatches": mismatches,
                "extracted": res["data"],
            }
        )

    accuracy = round((matched_fields / total_fields) * 100, 1) if total_fields else 0.0
    return {
        "ok": True,
        "documents_evaluated": len(manifest),
        "schema_valid_documents": docs_schema_valid,
        "field_accuracy_pct": accuracy,
        "matched_fields": f"{matched_fields}/{total_fields}",
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract structured JSON from SkillUp Academy invoices and forms."
    )
    parser.add_argument("file", nargs="?", help="Optional path to a single PDF file to extract.")
    parser.add_argument(
        "--mode",
        choices=["auto", "openai", "local"],
        default="auto",
        help="Extraction backend: 'openai' (uses OPENAI_API_KEY), 'local' (offline baseline), or 'auto'.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenAI model name when using openai mode.")
    args = parser.parse_args(argv)

    export_schema_file()

    if args.file:
        outcome = extract_from_pdf(args.file, mode=args.mode, model=args.model)
        if not outcome["ok"]:
            print(f"[ERROR] {outcome['error']}")
            return 1
        print(json.dumps(outcome["data"], indent=2))
        return 0

    report = evaluate_extraction(mode=args.mode, model=args.model)
    if not report["ok"]:
        print(f"[ERROR] {report['error']}")
        return 1

    print("=== SkillUp Academy Structured Extraction Report ===")
    print(f"Schema-valid docs : {report['schema_valid_documents']}/{report['documents_evaluated']}")
    print(f"Field accuracy    : {report['field_accuracy_pct']}% ({report['matched_fields']})")
    print("-" * 52)
    for item in report["results"]:
        if item["ok"]:
            print(
                f"[OK]   {item['file']} | mode={item['mode']} | type={item['doc_type']} "
                f"| fields={item['matched']}"
            )
        else:
            print(f"[FAIL] {item['file']} | {item['error']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())