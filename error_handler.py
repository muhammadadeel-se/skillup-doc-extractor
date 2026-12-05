import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from extract_documents import DEFAULT_MODEL, extract_from_pdf
from inspect_samples import BASE_DIR, inspect_document
from validate_fields import validate_extracted_fields

T = TypeVar("T")

ERROR_GUIDANCE: dict[str, str] = {
    "INVALID_INPUT": "Provide a non-empty path to an existing SkillUp Academy PDF document.",
    "FILE_NOT_FOUND": "Verify the file path and confirm the document was uploaded completely.",
    "UNSUPPORTED_FILE_TYPE": "Convert the document to a text-based PDF (.pdf) before running extraction.",
    "EMPTY_OR_CORRUPT_PDF": (
        "Re-export or re-download the PDF from the billing/LMS portal; "
        "the file is 0 bytes or structurally damaged."
    ),
    "API_AUTH_ERROR": "Check OPENAI_API_KEY in your environment variables or run with '--mode local'.",
    "API_QUOTA_EXCEEDED": (
        "Check OpenAI billing credits/spend limits, or switch to '--mode local' for offline processing."
    ),
    "API_TRANSIENT_ERROR": (
        "OpenAI service rate-limited or timed out after retries; re-run this quarantined file shortly."
    ),
    "SCHEMA_VALIDATION_ERROR": (
        "Inspect the PDF layout; the extracted output could not be repaired into the strict SkillUp JSON schema."
    ),
    "BUSINESS_RULE_VIOLATION": (
        "Review the flagged invoice math, date, or SUA student ID discrepancies in the error details."
    ),
    "UNEXPECTED_ERROR": (
        "Inspect the unexpected exception message and verify file permissions and environment setup."
    ),
}


class TransientPipelineError(Exception):
    """Raised for temporary external/API faults (429 rate limits, 503 overloads, network timeouts)."""


class NonRetryablePipelineError(Exception):
    """Raised when an error cannot be fixed by retrying (e.g., 401 auth or billing quota)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


DEFAULT_RETRYABLE_EXCEPTIONS: tuple[type[BaseException], ...] = (
    TransientPipelineError,
    TimeoutError,
    ConnectionError,
)


def run_with_transient_retry(
    operation: Callable[[], T],
    max_retries: int = 2,
    base_delay: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    retryable_exceptions: tuple[type[BaseException], ...] = DEFAULT_RETRYABLE_EXCEPTIONS,
) -> tuple[bool, T | dict, int]:
    """Execute an API/network operation with exponential backoff on explicit transient errors only.

    Programming errors (e.g., KeyError, TypeError, AttributeError) are not caught and propagate immediately.
    """
    last_message = "Transient operation failed"
    for attempt in range(1, max_retries + 2):
        try:
            return True, operation(), attempt
        except NonRetryablePipelineError as exc:
            return (
                False,
                {
                    "code": exc.code,
                    "message": exc.message,
                    "retryable": False,
                },
                attempt,
            )
        except retryable_exceptions as exc:
            last_message = f"{type(exc).__name__}: {exc}"
            if attempt <= max_retries:
                delay = base_delay * (2 ** (attempt - 1))
                if delay > 0:
                    sleep_fn(delay)

    return (
        False,
        {
            "code": "API_TRANSIENT_ERROR",
            "message": f"Operation failed after {max_retries + 1} attempts ({last_message}).",
            "retryable": True,
        },
        max_retries + 1,
    )


def _classify_inspection_error(error_text: str, file_path: str | Path | None = None) -> str:
    if file_path is not None and not Path(file_path).exists():
        return "FILE_NOT_FOUND"
    lower = error_text.lower()
    if "file not found" in lower or "does not exist" in lower or "no such file" in lower:
        return "FILE_NOT_FOUND"
    if (
        "unsupported" in lower
        or "extension" in lower
        or "not a pdf" in lower
        or (file_path is not None and Path(file_path).suffix.lower() != ".pdf")
    ):
        return "UNSUPPORTED_FILE_TYPE"
    if (
        "empty" in lower
        or "corrupt" in lower
        or "truncated" in lower
        or "eof marker" in lower
        or "no extractable text" in lower
        or "pdfreaderror" in lower
    ):
        return "EMPTY_OR_CORRUPT_PDF"
    return "UNEXPECTED_ERROR"


def _classify_extraction_error(error_text: str) -> str:
    lower = error_text.lower()
    if (
        "api_auth_error" in lower
        or "authentication" in lower
        or "invalid api key" in lower
        or "401" in lower
    ):
        return "API_AUTH_ERROR"
    if (
        "api_quota_exceeded" in lower
        or "insufficient_quota" in lower
        or "credit_balance_exhausted" in lower
    ):
        return "API_QUOTA_EXCEEDED"
    if (
        "api_transient_error" in lower
        or "rate limit" in lower
        or "timeout" in lower
        or "429" in lower
        or "503" in lower
    ):
        return "API_TRANSIENT_ERROR"
    if "openai_api_key is not set" in lower:
        return "API_AUTH_ERROR"
    return "SCHEMA_VALIDATION_ERROR"


def _failure_record(
    file_label: str,
    stage: str,
    code: str,
    message: str,
    details: list[dict] | None = None,
) -> dict:
    return {
        "ok": False,
        "status": "quarantined",
        "file": file_label,
        "stage": stage,
        "error_code": code,
        "error_message": message,
        "recommended_action": ERROR_GUIDANCE.get(code, ERROR_GUIDANCE["UNEXPECTED_ERROR"]),
        "details": details or [],
    }


def process_document_safely(
    file_path: str | Path | None,
    mode: str = "auto",
    model: str = DEFAULT_MODEL,
) -> dict:
    """Run ingestion, extraction, and domain validation inside a non-crashing error boundary."""
    if file_path is None or (isinstance(file_path, str) and not file_path.strip()):
        return _failure_record(
            file_label="<empty>",
            stage="input_validation",
            code="INVALID_INPUT",
            message="Empty file path provided; expected a path to a SkillUp Academy PDF.",
        )

    file_label = str(file_path)
    try:
        # Stage 1: Safe PDF inspection & corruption detection
        inspected = inspect_document(file_path)
        if not inspected["ok"]:
            code = _classify_inspection_error(inspected["error"], file_path)
            return _failure_record(
                file_label=file_label,
                stage="ingestion",
                code=code,
                message=inspected["error"],
            )

        # Stage 2: Structured JSON extraction (with schema validation repair loop)
        extracted = extract_from_pdf(
            file_path, mode=mode, model=model, validate_business_rules=False
        )
        if not extracted["ok"]:
            code = _classify_extraction_error(extracted["error"])
            return _failure_record(
                file_label=file_label,
                stage="extraction",
                code=code,
                message=extracted["error"],
            )

        # Stage 3: Deterministic SkillUp Academy domain field validation
        field_report = validate_extracted_fields(extracted["data"])
        if not field_report["ok"]:
            summary = "; ".join(
                f"{err['field']} ({err['rule']}): {err['message']}"
                for err in field_report["errors"]
            )
            return _failure_record(
                file_label=file_label,
                stage="field_validation",
                code="BUSINESS_RULE_VIOLATION",
                message=f"Document failed {len(field_report['errors'])} business rule(s): {summary}",
                details=field_report["errors"],
            )

        return {
            "ok": True,
            "status": "validated",
            "file": file_label,
            "mode": extracted["mode"],
            "doc_type": field_report["doc_type"],
            "document_id": field_report["document_id"],
            "warnings": field_report["warnings"],
            "data": field_report["data"],
        }
    except Exception as exc:
        return _failure_record(
            file_label=file_label,
            stage="unexpected",
            code="UNEXPECTED_ERROR",
            message=(
                f"Unhandled exception while processing '{file_label}': "
                f"{type(exc).__name__}: {exc}"
            ),
        )


def process_batch_directory(
    input_dir: str | Path = BASE_DIR / "samples",
    output_dir: str | Path | None = None,
    mode: str = "auto",
    model: str = DEFAULT_MODEL,
) -> dict:
    """Process all documents in a folder with per-file error isolation and dead-letter quarantine."""
    if input_dir is None or (isinstance(input_dir, str) and not input_dir.strip()):
        return {
            "ok": False,
            "error": "Empty directory path provided.",
        }

    directory = Path(input_dir)
    if not directory.exists() or not directory.is_dir():
        return {
            "ok": False,
            "error": f"Input directory not found or is not a folder: '{directory}'.",
        }

    candidate_files = sorted(
        p
        for p in directory.rglob("*")
        if p.is_file() and p.name != "ground_truth.json"
    )

    validated_records: list[dict] = []
    quarantined_records: list[dict] = []
    error_counts: Counter[str] = Counter()

    for doc_path in candidate_files:
        try:
            rel_label = str(doc_path.relative_to(BASE_DIR)).replace("\\", "/")
        except ValueError:
            rel_label = str(doc_path)

        outcome = process_document_safely(doc_path, mode=mode, model=model)
        outcome["file"] = rel_label
        if outcome["ok"]:
            validated_records.append(outcome)
        else:
            quarantined_records.append(outcome)
            error_counts[outcome["error_code"]] += 1

    total = len(candidate_files)
    succeeded = len(validated_records)
    quarantined = len(quarantined_records)
    clean_share = round((succeeded / total) * 100, 1) if total else 0.0

    written_files: dict[str, str] = {}
    if output_dir is not None:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        valid_file = out_path / "validated_records.json"
        quarantine_file = out_path / "quarantine_report.json"

        valid_file.write_text(
            json.dumps([rec["data"] for rec in validated_records], indent=2),
            encoding="utf-8",
        )
        quarantine_file.write_text(
            json.dumps(quarantined_records, indent=2),
            encoding="utf-8",
        )
        written_files = {
            "validated_records": str(valid_file),
            "quarantine_report": str(quarantine_file),
        }

    return {
        "ok": True,
        "input_dir": str(directory),
        "total_files": total,
        "succeeded": succeeded,
        "quarantined": quarantined,
        "unhandled_crashes": 0,
        "clean_yield_pct": clean_share,
        "error_breakdown": dict(sorted(error_counts.items())),
        "validated": validated_records,
        "quarantine": quarantined_records,
        "written_files": written_files,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fault-tolerant batch & single-file processor for SkillUp Academy documents."
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=str(BASE_DIR / "samples"),
        help="Path to a single file or a batch directory (defaults to 'samples/').",
    )
    parser.add_argument(
        "--out",
        dest="output_dir",
        help="Optional directory to write 'validated_records.json' and 'quarantine_report.json'.",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "openai", "local"],
        default="auto",
        help="Extraction backend: 'openai', 'local', or 'auto'.",
    )
    parser.add_argument(
        "--model", default=DEFAULT_MODEL, help="OpenAI model name when using openai mode."
    )
    args = parser.parse_args(argv)

    target_path = Path(args.target)
    if target_path.exists() and target_path.is_dir():
        summary = process_batch_directory(
            target_path, output_dir=args.output_dir, mode=args.mode, model=args.model
        )
        if not summary["ok"]:
            print(f"[ERROR] {summary['error']}")
            return 1

        print("=== SkillUp Academy Fault-Tolerant Batch Report ===")
        print(f"Files scanned     : {summary['total_files']}")
        print(f"Validated records : {summary['succeeded']}")
        print(f"Quarantined files : {summary['quarantined']}")
        print(f"Unhandled crashes : {summary['unhandled_crashes']}")
        if summary["error_breakdown"]:
            print(f"Error breakdown   : {summary['error_breakdown']}")
        print("-" * 54)
        for item in summary["validated"]:
            line = f"[OK]         {item['file']} -> {item['doc_type']} ({item['document_id']})"
            print(line)
        for item in summary["quarantine"]:
            q_line = f"[QUARANTINE] {item['file']} -> {item['error_code']}: {item['error_message']}"
            print(q_line)
        if summary["written_files"]:
            print("-" * 54)
            print(f"Saved validated records : {summary['written_files']['validated_records']}")
            print(f"Saved quarantine report : {summary['written_files']['quarantine_report']}")
        return 0

    outcome = process_document_safely(args.target, mode=args.mode, model=args.model)
    if not outcome["ok"]:
        print(f"[QUARANTINED] {outcome['file']} ({outcome['error_code']} at {outcome['stage']})")
        print(f"  Reason : {outcome['error_message']}")
        print(f"  Action : {outcome['recommended_action']}")
        return 1

    print(f"[VALIDATED] {outcome['file']} -> {outcome['doc_type']} ({outcome['document_id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())