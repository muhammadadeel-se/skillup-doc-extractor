import json
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from error_handler import (
    NonRetryablePipelineError,
    TransientPipelineError,
    main as error_cli_main,
    process_batch_directory,
    process_document_safely,
    run_with_transient_retry,
)
from generate_samples import BASE_DIR, generate_all


def test_main_path_mixed_batch_quarantine_and_transient_retry(tmp_path: Path):
    generate_all()

    # 1. Mixed batch across samples/ (4 valid academy PDFs + 3 broken edge-case files)
    out_dir = tmp_path / "batch_output"
    summary = process_batch_directory(BASE_DIR / "samples", output_dir=out_dir, mode="local")
    assert summary["ok"] is True
    assert summary["total_files"] == 7
    assert summary["succeeded"] == 4
    assert summary["quarantined"] == 3
    assert summary["unhandled_crashes"] == 0
    assert summary["error_breakdown"] == {
        "EMPTY_OR_CORRUPT_PDF": 2,
        "UNSUPPORTED_FILE_TYPE": 1,
    }

    # Verify exported JSON reports exist and contain exact counts
    valid_records = json.loads((out_dir / "validated_records.json").read_text(encoding="utf-8"))
    quarantine_records = json.loads((out_dir / "quarantine_report.json").read_text(encoding="utf-8"))
    assert len(valid_records) == 4
    assert len(quarantine_records) == 3
    assert all("recommended_action" in item for item in quarantine_records)

    # 2. Explicit transient API error (e.g. 429 rate limit) recovers automatically on retry
    attempts = {"count": 0}

    def flaky_api_call() -> str:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise TransientPipelineError("Simulated transient 429 rate limit")
        return "recovered_payload"

    ok, payload, total_attempts = run_with_transient_retry(
        flaky_api_call, max_retries=2, base_delay=0.0
    )
    assert ok is True
    assert payload == "recovered_payload"
    assert total_attempts == 2

    # 3. CLI batch execution exits 0 and writes reports cleanly
    cli_out = tmp_path / "cli_out"
    exit_code = error_cli_main([str(BASE_DIR / "samples"), "--out", str(cli_out), "--mode", "local"])
    assert exit_code == 0
    assert (cli_out / "validated_records.json").exists()


def test_failure_paths_empty_corrupt_business_violations_and_non_retryable_errors(
    tmp_path: Path, monkeypatch
):
    # 1. Empty string / None path handled without crashing
    empty_path_res = process_document_safely("   ", mode="local")
    assert empty_path_res["ok"] is False
    assert empty_path_res["error_code"] == "INVALID_INPUT"

    none_path_res = process_document_safely(None, mode="local")
    assert none_path_res["ok"] is False
    assert none_path_res["error_code"] == "INVALID_INPUT"

    # 2. Missing file & missing batch directory handled cleanly
    missing_file_res = process_document_safely(tmp_path / "missing_invoice.pdf", mode="local")
    assert missing_file_res["ok"] is False
    assert missing_file_res["error_code"] == "FILE_NOT_FOUND"

    missing_dir_res = process_batch_directory(tmp_path / "no_such_folder", mode="local")
    assert missing_dir_res["ok"] is False
    assert "not found" in missing_dir_res["error"].lower()

    # 3. Unsupported file type (.txt) & corrupted PDF classified accurately
    txt_file = tmp_path / "student_notes.txt"
    txt_file.write_text("Student ID: SUA-9001", encoding="utf-8")
    txt_res = process_document_safely(txt_file, mode="local")
    assert txt_res["ok"] is False
    assert txt_res["error_code"] == "UNSUPPORTED_FILE_TYPE"

    corrupt_pdf = tmp_path / "broken_receipt.pdf"
    corrupt_pdf.write_bytes(b"%PDF-1.4\n%%EOF_BROKEN")
    corrupt_res = process_document_safely(corrupt_pdf, mode="local")
    assert corrupt_res["ok"] is False
    assert corrupt_res["error_code"] == "EMPTY_OR_CORRUPT_PDF"

    # 4. Business rule violation (impossible Feb 30 date) quarantined with failing field & discrepancy
    bad_date_invoice = {
        "doc_type": "invoice",
        "document_id": "INV-2026-3099",
        "issue_date": "2026-02-30",
        "raw_date": "2026-02-30",
        "person_or_org_name": "Sana Mir",
        "student_id": "SUA-9201",
        "course_or_track": "Data Engineering Track",
        "payment_mode_or_status": "PAID",
        "total_amount": 42000.0,
        "currency": "PKR",
        "line_items": [
            {
                "description": "Data Engineering Track",
                "quantity": 1,
                "unit_price": 40000.0,
                "line_total": 40000.0,
            }
        ],
        "missing_or_uncertain_fields": [],
    }
    batch_in = tmp_path / "incoming"
    batch_in.mkdir()
    flagged_pdf = batch_in / "inv_2026_3099_bad_date.pdf"
    flagged_pdf.write_bytes(b"%PDF-1.4\n%stub")

    monkeypatch.setattr(
        "error_handler.inspect_document",
        lambda _: {"ok": True, "text": "Invoice No: INV-2026-3099"},
    )
    monkeypatch.setattr(
        "error_handler.extract_from_pdf",
        lambda *args, **kwargs: {"ok": True, "mode": "local", "data": bad_date_invoice},
    )

    biz_err_res = process_document_safely(flagged_pdf, mode="local")
    assert biz_err_res["ok"] is False
    assert biz_err_res["error_code"] == "BUSINESS_RULE_VIOLATION"
    assert biz_err_res["stage"] == "field_validation"
    assert len(biz_err_res["details"]) == 1
    detail = biz_err_res["details"][0]
    assert detail["field"] == "issue_date"
    assert detail["rule"] == "invalid_calendar_date"
    assert "2026-02-30" in detail["message"]

    # Also verify the written quarantine_report.json preserves the filename, failing field, and discrepancy
    batch_out = tmp_path / "quarantine_check"
    process_batch_directory(batch_in, output_dir=batch_out, mode="local")
    written_quarantine = json.loads((batch_out / "quarantine_report.json").read_text(encoding="utf-8"))
    assert len(written_quarantine) == 1
    assert written_quarantine[0]["file"].endswith("inv_2026_3099_bad_date.pdf")
    assert written_quarantine[0]["details"][0]["field"] == "issue_date"
    assert "2026-02-30" in written_quarantine[0]["details"][0]["message"]

    # 5. Non-retryable error (401 auth / quota exceeded) stops immediately on attempt 1
    non_retry_calls = {"count": 0}

    def auth_fail_call():
        non_retry_calls["count"] += 1
        raise NonRetryablePipelineError("API_AUTH_ERROR", "Invalid OpenAI API key (401).")

    ok, err_info, used_attempts = run_with_transient_retry(
        auth_fail_call, max_retries=3, base_delay=0.0
    )
    assert ok is False
    assert used_attempts == 1
    assert non_retry_calls["count"] == 1
    assert err_info["code"] == "API_AUTH_ERROR"

    # 6. Persistent transient error exhausts max_retries cleanly without raising
    always_timeout_calls = {"count": 0}

    def persistent_timeout():
        always_timeout_calls["count"] += 1
        raise ConnectionError("Service unavailable (503)")

    ok_t, err_t, attempts_t = run_with_transient_retry(
        persistent_timeout, max_retries=2, base_delay=0.0
    )
    assert ok_t is False
    assert attempts_t == 3
    assert err_t["code"] == "API_TRANSIENT_ERROR"

    # 7. Programming bug (KeyError) is NOT swallowed or retried—propagates immediately on attempt 1
    bug_calls = {"count": 0}

    def internal_code_bug():
        bug_calls["count"] += 1
        raise KeyError("unexpected_internal_key")

    with pytest.raises(KeyError):
        run_with_transient_retry(internal_code_bug, max_retries=2, base_delay=0.0)
    assert bug_calls["count"] == 1