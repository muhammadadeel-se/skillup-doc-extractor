import json
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

BASE_DIR = Path(__file__).resolve().parent
SAMPLES_DIR = BASE_DIR / "samples"
INVOICES_DIR = SAMPLES_DIR / "invoices"
FORMS_DIR = SAMPLES_DIR / "forms"
EDGE_DIR = SAMPLES_DIR / "edge_cases"


def _create_clean_invoice(path: Path) -> dict:
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 740, "SkillUp Academy - Official Tax Invoice")

    c.setFont("Helvetica", 10)
    c.drawString(50, 715, "Invoice No: INV-2026-1041")
    c.drawString(50, 700, "Issue Date: 2026-11-18")
    c.drawString(50, 685, "Due Date: 2026-12-02")
    c.drawString(50, 665, "Billed To: Ayesha Tariq (Student ID: SUA-8821)")
    c.drawString(50, 650, "Email: ayesha.tariq@example.com")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, 615, "Course / Item")
    c.drawString(360, 615, "Qty")
    c.drawString(430, 615, "Amount (PKR)")
    c.line(50, 610, 540, 610)

    c.setFont("Helvetica", 10)
    c.drawString(50, 590, "Applied Python & AI Engineering Cohort")
    c.drawString(360, 590, "1")
    c.drawString(430, 590, "45,000.00")

    c.drawString(50, 570, "Cloud Lab Sandbox Access (3 Months)")
    c.drawString(360, 570, "1")
    c.drawString(430, 570, "5,000.00")

    c.line(50, 555, 540, 555)
    c.drawString(360, 535, "Subtotal:")
    c.drawString(430, 535, "50,000.00")
    c.drawString(360, 520, "Tax (5%):")
    c.drawString(430, 520, "2,500.00")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(360, 500, "Total Due:")
    c.drawString(430, 500, "52,500.00")
    c.save()

    return {
        "file": str(path.relative_to(BASE_DIR)).replace("\\", "/"),
        "doc_type": "invoice",
        "layout_note": "clean_standard",
        "expected": {
            "invoice_number": "INV-2026-1041",
            "date": "2026-11-18",
            "person_name": "Ayesha Tariq",
            "student_id": "SUA-8821",
            "total_amount": "52,500.00",
            "currency": "PKR",
        },
    }


def _create_overlapping_invoice(path: Path) -> dict:
    """Simulates a messy corporate invoice where long descriptions collide with price columns."""
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, 750, "SKILLUP ACADEMY | CORPORATE TRAINING BILLING")
    c.setFont("Helvetica", 9)
    # Tight header with intentional near-overlap
    c.drawString(40, 730, "Ref#: INV-2026-1098-CORP")
    c.drawString(175, 730, "Date: 24/11/2026")
    c.drawString(270, 730, "Client: NexaTech Solutions Pvt Ltd")

    c.drawString(40, 695, "Description")
    c.drawString(290, 695, "Unit Fee")
    c.drawString(360, 695, "Seats")
    c.drawString(420, 695, "Line Total")

    # Intentional text collision between long title and Unit Fee column
    c.drawString(
        40,
        675,
        "Enterprise Full-Stack Web & DevOps Bootcamp (Batch 14 - Weekend Live Track)",
    )
    c.drawString(290, 675, "38,000")
    c.drawString(365, 675, "6")
    c.drawString(420, 675, "228,000")

    c.drawString(40, 655, "Dedicated Mentor Office Hours & Capstone Review")
    c.drawString(290, 655, "12,000")
    c.drawString(365, 655, "1")
    c.drawString(420, 655, "12,000")

    c.setFont("Helvetica-Bold", 10)
    c.drawString(40, 620, "Grand Total (Exempt): PKR 240,000 | Payment Status: PARTIAL_PAID")
    c.save()

    return {
        "file": str(path.relative_to(BASE_DIR)).replace("\\", "/"),
        "doc_type": "invoice",
        "layout_note": "overlapping_columns_and_slash_date",
        "expected": {
            "invoice_number": "INV-2026-1098-CORP",
            "date": "24/11/2026",
            "person_name": "NexaTech Solutions Pvt Ltd",
            "total_amount": "240,000",
            "currency": "PKR",
        },
    }


def _create_enrollment_form(path: Path) -> dict:
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, 745, "SkillUp Academy - Student Enrollment Form")

    c.setFont("Helvetica", 10)
    fields = [
        ("Form ID:", "FRM-ENR-304"),
        ("Submission Date:", "2026-11-20"),
        ("Full Name:", "Bilal Mahmood"),
        ("Phone:", "+92-300-5550194"),
        ("Email:", "bilal.mahmood@example.com"),
        ("Selected Track:", "UI/UX Product Design Cohort"),
        ("Payment Mode:", "[X] 2-Installment Plan   [ ] Full Upfront"),
        ("Scholarship Code:", "MERIT15"),
    ]
    y = 710
    for label, value in fields:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(50, y, label)
        c.setFont("Helvetica", 10)
        c.drawString(175, y, value)
        y -= 24

    c.drawString(50, y - 10, "Applicant Notes: Requesting evening slot (7 PM - 9 PM PKT) due to day job.")
    c.save()

    return {
        "file": str(path.relative_to(BASE_DIR)).replace("\\", "/"),
        "doc_type": "enrollment_form",
        "layout_note": "structured_key_value_with_checkboxes",
        "expected": {
            "form_id": "FRM-ENR-304",
            "date": "2026-11-20",
            "person_name": "Bilal Mahmood",
            "track": "UI/UX Product Design Cohort",
            "payment_mode": "2-Installment Plan",
        },
    }


def _create_messy_refund_form(path: Path) -> dict:
    """Simulates a misaligned form with missing optional fields and split-line values."""
    c = canvas.Canvas(str(path), pagesize=letter)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(55, 740, "SkillUp Academy -- Course Deferral / Refund Request")

    c.setFont("Helvetica", 10)
    # Misaligned coordinates and blank fields
    c.drawString(55, 705, "Ticket Ref: FRM-RFD-089")
    c.drawString(310, 712, "Filed On: Nov 22, 2026")
    c.drawString(55, 675, "Student Name: Hina Zafar")
    c.drawString(55, 650, "Student ID: ")  # Intentionally blank
    c.drawString(55, 625, "Enrolled Course: Data Analytics with SQL & PowerBI")
    c.drawString(55, 595, "Request Type: [ ] Full Refund   [X] Defer to Jan 2027 Cohort")
    c.drawString(55, 565, "Amount Paid: PKR 28,500")
    c.drawString(55, 535, "Reason: Relocating to Lahore in December; cannot attend live labs.")
    c.save()

    return {
        "file": str(path.relative_to(BASE_DIR)).replace("\\", "/"),
        "doc_type": "refund_form",
        "layout_note": "misaligned_coordinates_and_missing_student_id",
        "expected": {
            "form_id": "FRM-RFD-089",
            "date": "Nov 22, 2026",
            "person_name": "Hina Zafar",
            "student_id": None,
            "amount_paid": "28,500",
        },
    }


def generate_all() -> list[dict]:
    for folder in (INVOICES_DIR, FORMS_DIR, EDGE_DIR):
        folder.mkdir(parents=True, exist_ok=True)

    manifest = [
        _create_clean_invoice(INVOICES_DIR / "inv_2026_1041_clean.pdf"),
        _create_overlapping_invoice(INVOICES_DIR / "inv_2026_1098_overlapping.pdf"),
        _create_enrollment_form(FORMS_DIR / "frm_enr_304_standard.pdf"),
        _create_messy_refund_form(FORMS_DIR / "frm_rfd_089_misaligned.pdf"),
    ]

    # Edge-case fixtures for failure-path verification
    (EDGE_DIR / "empty_invoice.pdf").write_bytes(b"")
    (EDGE_DIR / "corrupted_form.pdf").write_bytes(b"%PDF-1.4\n%%%BROKEN_STREAM_DATA%%%")
    (EDGE_DIR / "notes.txt").write_text("Plain text file, not a PDF.", encoding="utf-8")

    manifest_path = SAMPLES_DIR / "ground_truth.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    records = generate_all()
    print(f"Generated {len(records)} SkillUp Academy sample documents and 3 edge-case fixtures.")

def generate_holdout() -> dict:
    """Generate the unseen Pakistani corporate holdout invoice and manifest."""
    import json
    from pathlib import Path
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    holdout_dir = Path(__file__).resolve().parent / "holdout"
    holdout_dir.mkdir(parents=True, exist_ok=True)

    holdout_inv = holdout_dir / "inv_2026_1142_corporate_holdout.pdf"
    c = canvas.Canvas(str(holdout_inv), pagesize=letter)
    lines = [
        (50, 750, "SkillUp Academy - Corporate Training Invoice", 15),
        (50, 725, "Invoice No: INV-2026-1142", 11),
        (50, 708, "Issue Date: 2026-12-04", 11),
        (50, 691, "Client: TechVista Solutions (Pvt.) Ltd.", 11),
        (50, 660, "Description                                    Qty    Amount (PKR)", 10),
        (50, 642, "Enterprise Cloud & DevOps Bootcamp             4      60,000.00", 10),
        (50, 610, "Subtotal: PKR 60,000.00", 11),
        (50, 593, "Educational Tax (5%): PKR 3,000.00", 11),
        (50, 574, "Total Due: PKR 63,000.00", 12),
        (50, 552, "Payment Status: PAID", 11),
    ]
    for x, y, text, size in lines:
        c.setFont("Helvetica", size)
        c.drawString(x, y, text)
    c.save()

    holdout_gt = [
        {
            "file": "holdout/inv_2026_1142_corporate_holdout.pdf",
            "expected": {
                "invoice_number": "INV-2026-1142",
                "date": "2026-12-04",
                "person_name": "TechVista Solutions (Pvt.) Ltd.",
                "total_amount": "63,000.00",
                "currency": "PKR",
            },
        }
    ]
    holdout_gt_path = holdout_dir / "holdout_ground_truth.json"
    holdout_gt_path.write_text(json.dumps(holdout_gt, indent=2), encoding="utf-8")
    return {
        "holdout_dir": str(holdout_dir),
        "holdout_ground_truth": str(holdout_gt_path),
    }


if __name__ == "__main__":
    generate_holdout()
