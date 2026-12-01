import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from extract_documents import (
    evaluate_extraction,
    extract_from_pdf,
    extract_with_validation_loop,
)
from extraction_prompt import build_extraction_messages
from extraction_schema import (
    export_schema_file,
    validate_extracted_payload,
)
from generate_samples import BASE_DIR, generate_all


def _valid_invoice_payload(doc_id: str = "INV-2026-2001", **overrides) -> dict:
    base = {
        "doc_type": "invoice",
        "document_id": doc_id,
        "issue_date": "2026-11-28",
        "raw_date": "28/11/2026",
        "person_or_org_name": "Zainab Raza",
        "student_id": "SUA-9102",
        "course_or_track": "Applied Python & AI Engineering Cohort",
        "payment_mode_or_status": "PAID",
        "total_amount": 45000.0,
        "currency": "PKR",
        "line_items": [
            {
                "description": "Applied Python & AI Engineering Cohort",
                "quantity": 1,
                "unit_price": 45000.0,
                "line_total": 45000.0,
            }
        ],
        "missing_or_uncertain_fields": [],
    }
    base.update(overrides)
    return base


def test_main_path_prompt_schema_and_skillup_extraction(tmp_path: Path):
    generate_all()

    schema_path = export_schema_file(tmp_path / "schema.json")
    loaded_schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert loaded_schema["additionalProperties"] is False
    assert "doc_type" in loaded_schema["required"]

    messages = build_extraction_messages("Invoice No: INV-2026-1041\nBilled To: Ayesha Tariq")
    assert len(messages) == 2
    assert "SkillUp Academy" in messages[0]["content"]
    assert "INV-2026-1041" in messages[1]["content"]

    report = evaluate_extraction(mode="local")
    assert report["ok"] is True
    assert report["schema_valid_documents"] == 4
    assert report["field_accuracy_pct"] == 100.0

    # Verify null-safe handling on refund form with missing Student ID
    refund_res = extract_from_pdf(
        BASE_DIR / "samples/forms/frm_rfd_089_misaligned.pdf", mode="local"
    )
    assert refund_res["ok"] is True
    assert refund_res["data"]["student_id"] is None
    assert "student_id" in refund_res["data"]["missing_or_uncertain_fields"]
    assert refund_res["data"]["payment_mode_or_status"] == "Defer to Jan 2027 Cohort"


def test_validation_loop_on_ten_edge_case_invoices():
    """Exercise parse -> validate -> repair re-prompt across 10 noisy/edge-case invoices."""
    edge_cases = [
        # 1. Model returns 600+ chars of conversational prose before JSON -> truncated cleanly & fixed on retry 1
        (
            "Invoice No: INV-2026-2001\nDate: 28/11/2026\nBilled To: Zainab Raza\nTotal: PKR 45,000",
            [
                ("Sure! Here is a detailed breakdown of the invoice fields. " * 12)
                + json.dumps(_valid_invoice_payload("INV-2026-2001")),
                json.dumps(_valid_invoice_payload("INV-2026-2001")),
            ],
            True,
            2,
        ),
        # 2. Model formats total_amount as comma string -> isolated as valid JSON snippet & fixed on retry 1
        (
            "Invoice No: INV-2026-2002\nDate: 2026-11-28\nBilled To: Usman Tariq\nTotal: PKR 52,500.00",
            [
                json.dumps(_valid_invoice_payload("INV-2026-2002", total_amount="52,500.00")),
                json.dumps(_valid_invoice_payload("INV-2026-2002", total_amount=52500.0)),
            ],
            True,
            2,
        ),
        # 3. Model puts unnormalized slash date in issue_date -> isolated & fixed to ISO YYYY-MM-DD on retry
        (
            "Ref#: INV-2026-2003\nDate: 24/11/2026\nClient: NexaTech Pvt Ltd\nTotal: PKR 240,000",
            [
                json.dumps(_valid_invoice_payload("INV-2026-2003", issue_date="24/11/2026")),
                json.dumps(_valid_invoice_payload("INV-2026-2003", issue_date="2026-11-24")),
            ],
            True,
            2,
        ),
        # 4. Model omits required 'missing_or_uncertain_fields' key -> fixed on retry
        (
            "Invoice No: INV-2026-2004\nDate: 2026-11-25\nBilled To: Hira Khan\nTotal: PKR 30,000",
            [
                json.dumps(
                    {
                        k: v
                        for k, v in _valid_invoice_payload("INV-2026-2004").items()
                        if k != "missing_or_uncertain_fields"
                    }
                ),
                json.dumps(_valid_invoice_payload("INV-2026-2004")),
            ],
            True,
            2,
        ),
        # 5. Model hallucinates extra top-level key (violates extra='forbid') -> fixed on retry
        (
            "Invoice No: INV-2026-2005\nDate: 2026-11-26\nBilled To: Bilal Ahmed\nTotal: PKR 45,000",
            [
                json.dumps(_valid_invoice_payload("INV-2026-2005", confidence_score=0.98)),
                json.dumps(_valid_invoice_payload("INV-2026-2005")),
            ],
            True,
            2,
        ),
        # 6. Corporate multi-seat invoice with missing student_id (null + flagged)
        (
            "Ref#: INV-2026-2006-CORP\nClient: CloudPulse Systems\nSeats: 8\nGrand Total: PKR 304,000",
            [
                json.dumps(
                    _valid_invoice_payload(
                        "INV-2026-2006-CORP",
                        person_or_org_name="CloudPulse Systems",
                        student_id=None,
                        total_amount=304000.0,
                        missing_or_uncertain_fields=["student_id"],
                    )
                )
            ],
            True,
            1,
        ),
        # 7. 100% merit scholarship invoice with 0.0 total_amount
        (
            "Invoice No: INV-2026-2007\nBilled To: Sara Malik (SUA-9110)\nScholarship: 100%\nTotal Due: PKR 0.00",
            [
                json.dumps(
                    _valid_invoice_payload(
                        "INV-2026-2007",
                        person_or_org_name="Sara Malik",
                        student_id="SUA-9110",
                        total_amount=0.0,
                    )
                )
            ],
            True,
            1,
        ),
        # 8. Nested failure at line_items.1.quantity -> isolates ONLY line_items[1] (not line_items[0]) & fixes on retry
        (
            "Invoice No: INV-2026-2008\nBilled To: Hamza Noor\nItem 1: Cohort (45,000)\nItem 2: Lab Add-on (15,000)\nTotal: PKR 60,000",
            [
                json.dumps(
                    _valid_invoice_payload(
                        "INV-2026-2008",
                        person_or_org_name="Hamza Noor",
                        total_amount=60000.0,
                        line_items=[
                            {
                                "description": "Applied Python & AI Engineering Cohort",
                                "quantity": 1,
                                "unit_price": 45000.0,
                                "line_total": 45000.0,
                            },
                            {
                                "description": "Cloud Sandbox Lab Add-on",
                                "quantity": 0,
                                "unit_price": 15000.0,
                                "line_total": 0.0,
                            },
                        ],
                    )
                ),
                json.dumps(
                    _valid_invoice_payload(
                        "INV-2026-2008",
                        person_or_org_name="Hamza Noor",
                        total_amount=60000.0,
                        line_items=[
                            {
                                "description": "Applied Python & AI Engineering Cohort",
                                "quantity": 1,
                                "unit_price": 45000.0,
                                "line_total": 45000.0,
                            },
                            {
                                "description": "Cloud Sandbox Lab Add-on",
                                "quantity": 1,
                                "unit_price": 15000.0,
                                "line_total": 15000.0,
                            },
                        ],
                    )
                ),
            ],
            True,
            2,
        ),
        # 9. Two consecutive bad outputs (prose then wrong doc_type enum) -> fixed on 3rd attempt
        (
            "Invoice No: INV-2026-2009\nBilled To: Mariam Siddiqui\nTotal: PKR 28,500",
            [
                "Not valid JSON at all",
                json.dumps(_valid_invoice_payload("INV-2026-2009", doc_type="receipt")),
                json.dumps(_valid_invoice_payload("INV-2026-2009", total_amount=28500.0)),
            ],
            True,
            3,
        ),
        # 10. Persistent prose drift across all retries -> fails cleanly with actionable error message
        (
            "Invoice No: INV-2026-2010\nBilled To: Noisy Scan Text",
            [
                "Sorry, I cannot format this as JSON.",
                "Still returning plain text instead of JSON.",
                "Final prose response without braces.",
            ],
            False,
            3,
        ),
    ]

    assert len(edge_cases) == 10

    for invoice_text, scripted_outputs, expected_ok, expected_attempts in edge_cases:
        calls: list[list[dict[str, str]]] = []

        def fake_model(messages: list[dict[str, str]], seq=scripted_outputs) -> str:
            idx = len(calls)
            calls.append([dict(m) for m in messages])
            return seq[idx]

        result = extract_with_validation_loop(invoice_text, model_fn=fake_model, max_retries=2)
        assert result["ok"] is expected_ok
        assert result["attempts"] == expected_attempts

        # Verify retry snippet: intact valid JSON on schema errors (and single element on nested list errors)
        if expected_attempts > 1:
            assistant_snippet = calls[1][-2]["content"]
            retry_prompt = calls[1][-1]["content"]
            if assistant_snippet.startswith("{"):
                parsed_snippet = json.loads(assistant_snippet)
                assert isinstance(parsed_snippet, dict)
                if "line_items[1]" in parsed_snippet:
                    assert "Applied Python & AI Engineering Cohort" not in assistant_snippet
            else:
                assert len(assistant_snippet) <= 203
            assert retry_prompt.startswith("Return ONLY valid JSON matching the schema above.")
            assert "additionalProperties" not in retry_prompt

        # Verify persistent failure returns an actionable error message without raising
        if not expected_ok:
            assert "Verify the source PDF text" in result["error"]


def test_failure_paths_bad_json_schema_violations_and_broken_inputs(tmp_path: Path, monkeypatch):
    # 1. Malformed JSON string
    bad_json = validate_extracted_payload("{not-valid-json")
    assert bad_json["ok"] is False
    assert "Malformed JSON" in bad_json["error"]

    # 2. Schema violation (invalid doc_type and non-numeric total_amount)
    invalid_schema = validate_extracted_payload(
        {
            "doc_type": "unknown_type",
            "document_id": "INV-1",
            "issue_date": "2026-11-29",
            "raw_date": "2026-11-29",
            "person_or_org_name": "Ali",
            "student_id": None,
            "course_or_track": None,
            "payment_mode_or_status": None,
            "total_amount": "fifty thousand",
            "currency": "PKR",
            "line_items": [],
            "missing_or_uncertain_fields": [],
        }
    )
    assert invalid_schema["ok"] is False
    assert "Schema validation failed" in invalid_schema["error"]

    # 3. Empty document text passed to prompt builder
    try:
        build_extraction_messages("   ")
        assert False, "Expected ValueError for empty document text"
    except ValueError as exc:
        assert "empty document text" in str(exc).lower()

    # 4. Broken/empty PDF passed to extract_from_pdf
    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")
    pdf_err = extract_from_pdf(empty_pdf, mode="local")
    assert pdf_err["ok"] is False
    assert "Empty file" in pdf_err["error"]

    # 5. Missing OPENAI_API_KEY when openai mode is explicitly requested
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    generate_all()
    api_err = extract_from_pdf(
        BASE_DIR / "samples/invoices/inv_2026_1041_clean.pdf", mode="openai"
    )
    assert api_err["ok"] is False
    assert "OPENAI_API_KEY" in api_err["error"]