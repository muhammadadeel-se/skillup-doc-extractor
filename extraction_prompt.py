import json
from extraction_schema import SKILLUP_EXTRACTION_SCHEMA

SYSTEM_PROMPT = """You are a senior data extraction engine for SkillUp Academy, an online technical training academy.
Your job is to extract structured billing and student-form fields from raw PDF text into a single JSON object matching the required JSON Schema.

Follow these domain rules strictly:
1. Document Classification:
   - Classify as "invoice" for student tuition invoices or corporate training bills.
   - Classify as "enrollment_form" for student enrollment applications.
   - Classify as "refund_form" for course deferral or refund request forms.
2. Never Hallucinate Blank Fields:
   - If a label appears with no value (e.g., "Student ID: ") or does not apply to that document type, set the field to null and add the field name to "missing_or_uncertain_fields".
3. Checkbox Disambiguation:
   - For ASCII checkboxes like "[X] 2-Installment Plan   [ ] Full Upfront" or "[ ] Full Refund   [X] Defer to Jan 2027 Cohort", extract ONLY the option marked with [X] into "payment_mode_or_status".
4. Tight Multi-Column Tables:
   - On corporate invoices where long course names sit directly adjacent to numeric columns (e.g., "Bootcamp ... 38,000 6 228,000"), separate the text description from unit_price, quantity, and line_total without merging numbers into the title.
5. Date & Currency Normalization:
   - Preserve the exact source string in "raw_date" and convert "issue_date" to ISO YYYY-MM-DD (e.g., "24/11/2026" -> "2026-11-24", "Nov 22, 2026" -> "2026-11-22").
   - Strip commas and currency prefixes from "total_amount" so it is a clean number (e.g., "PKR 52,500.00" -> 52500.0).
6. Output Format:
   - Return ONLY valid JSON conforming to the schema—no markdown fences or commentary."""


def build_extraction_messages(document_text: str) -> list[dict[str, str]]:
    """Construct system and user messages for SkillUp Academy structured extraction."""
    cleaned = document_text.strip()
    if not cleaned:
        raise ValueError("Cannot build extraction prompt from empty document text.")

    schema_text = json.dumps(SKILLUP_EXTRACTION_SCHEMA, indent=2)
    user_prompt = (
        "Extract the structured record from the following SkillUp Academy document text "
        "according to this JSON Schema:\n\n"
        f"JSON_SCHEMA:\n{schema_text}\n\n"
        f"DOCUMENT_TEXT:\n\"\"\"\n{cleaned}\n\"\"\""
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


if __name__ == "__main__":
    sample_preview = "Invoice No: INV-2026-1041\nIssue Date: 2026-11-18\nBilled To: Ayesha Tariq (Student ID: SUA-8821)"
    messages = build_extraction_messages(sample_preview)
    print("=== SYSTEM PROMPT ===")
    print(messages[0]["content"])
    print("\n=== USER PROMPT (PREVIEW) ===")
    print(messages[1]["content"][:900] + "\n... [schema & document text truncated for preview]")