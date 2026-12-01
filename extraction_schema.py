import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_DIR = BASE_DIR / "schema"
SCHEMA_FILE = SCHEMA_DIR / "skillup_extraction_schema.json"

SKILLUP_EXTRACTION_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "required": [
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
    ],
    "properties": {
        "doc_type": {
            "type": "string",
            "enum": ["invoice", "enrollment_form", "refund_form"],
            "description": "Category of SkillUp Academy document.",
        },
        "document_id": {
            "type": "string",
            "description": "Primary identifier such as Invoice No, Ref#, Form ID, or Ticket Ref.",
        },
        "issue_date": {
            "type": "string",
            "description": "Document date normalized to ISO YYYY-MM-DD format.",
        },
        "raw_date": {
            "type": "string",
            "description": "Exact date string as written in the source document.",
        },
        "person_or_org_name": {
            "type": "string",
            "description": "Full name of the student or corporate client organization.",
        },
        "student_id": {
            "type": ["string", "null"],
            "description": "SkillUp student identifier (e.g., SUA-8821) or null if absent or corporate.",
        },
        "course_or_track": {
            "type": ["string", "null"],
            "description": "Primary course, cohort, or bootcamp title.",
        },
        "payment_mode_or_status": {
            "type": ["string", "null"],
            "description": "Selected checkbox option (e.g., 2-Installment Plan, Defer to Jan 2027 Cohort) or payment status (e.g., PARTIAL_PAID).",
        },
        "total_amount": {
            "type": ["number", "null"],
            "description": "Final total or amount paid as a plain float without commas or currency symbols; null if not listed.",
        },
        "currency": {
            "type": ["string", "null"],
            "description": "Three-letter currency code (e.g., PKR) if an amount is present, otherwise null.",
        },
        "line_items": {
            "type": "array",
            "description": "Itemized invoice rows; empty array for single-record forms.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["description", "quantity", "unit_price", "line_total"],
                "properties": {
                    "description": {"type": "string"},
                    "quantity": {"type": "integer"},
                    "unit_price": {"type": ["number", "null"]},
                    "line_total": {"type": ["number", "null"]},
                },
            },
        },
        "missing_or_uncertain_fields": {
            "type": "array",
            "items": {"type": "string"},
            "description": "List of schema field names that were blank, missing, or not applicable in the source document.",
        },
    },
}


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1)
    quantity: int = Field(ge=1)
    unit_price: float | None = None
    line_total: float | None = None


class SkillUpExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_type: Literal["invoice", "enrollment_form", "refund_form"]
    document_id: str = Field(min_length=1)
    issue_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    raw_date: str = Field(min_length=1)
    person_or_org_name: str = Field(min_length=1)
    student_id: str | None = None
    course_or_track: str | None = None
    payment_mode_or_status: str | None = None
    total_amount: float | None = None
    currency: str | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    missing_or_uncertain_fields: list[str] = Field(default_factory=list)


def export_schema_file(target_path: Path = SCHEMA_FILE) -> Path:
    """Write the strict JSON schema to disk so clients and reviewers can inspect it directly."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(SKILLUP_EXTRACTION_SCHEMA, indent=2), encoding="utf-8")
    return target_path


def validate_extracted_payload(payload: str | dict) -> dict:
    """Validate raw JSON text or a Python dict against SkillUpExtractionResult."""
    if isinstance(payload, str):
        stripped = payload.strip()
        if not stripped:
            return {"ok": False, "error": "Empty extraction payload: expected valid JSON object."}
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError as exc:
            return {"ok": False, "error": f"Malformed JSON output: {exc}"}
    elif isinstance(payload, dict):
        parsed = payload
    else:
        return {
            "ok": False,
            "error": f"Unsupported payload type '{type(payload).__name__}': expected JSON string or dict.",
        }

    try:
        validated = SkillUpExtractionResult.model_validate(parsed)
    except ValidationError as exc:
        first_err = exc.errors()[0]
        field_loc = ".".join(str(part) for part in first_err["loc"]) or "root"
        return {
            "ok": False,
            "error": f"Schema validation failed at '{field_loc}': {first_err['msg']}",
        }

    return {"ok": True, "data": validated.model_dump()}


if __name__ == "__main__":
    out = export_schema_file()
    print(f"Exported strict JSON schema to: {out}")