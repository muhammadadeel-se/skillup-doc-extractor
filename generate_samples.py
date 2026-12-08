import json
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

BASE_DIR = Path(__file__).resolve().parent
SAMPLES_DIR = BASE_DIR / "samples"
HOLDOUT_DIR = BASE_DIR / "holdout"


def _write_pdf_lines(pdf_path: Path, lines: list[tuple[float, float, str, int]]) -> None:
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(pdf_path), pagesize=letter)
    for x, y, text, size in lines:
        c.setFont("Helvetica", size)
        c.drawString(x, y, text)
    c.save()


def generate_all() -> dict:
    """Generate deterministic SkillUp Academy sample PDFs, edge cases, and unseen holdout files."""
    inv_dir = SAMPLES_DIR / "invoices"
    frm_dir = SAMPLES_DIR / "forms"
    edge_dir = SAMPLES_DIR / "edge_cases"
    inv_dir.mkdir(parents=True, exist_ok=True)
    frm_dir.mkdir(parents=True, exist_ok=True)
    edge_dir.mkdir(parents=True, exist_ok=True)
    HOLDOUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Clean baseline tuition invoice
    clean_inv = inv_dir / "inv_2026_1041_clean.pdf"
    _write_pdf_lines(
        clean_inv,
        [
            (50, 750, "SkillUp Academy - Tuition Invoice", 15),
            (50, 725, "Invoice No: INV-2026-1041", 11),
            (50, 708, "Issue Date: 2026-11-18", 11),
            (50, 691, "Billed To: Ayesha Tariq (Student ID: SUA-4821)", 11),
            (50, 660, "Description                                    Qty    Amount (PKR)", 10),
            (50, 642, "Full-Stack AI Engineering Cohort               1      45,000.00", 10),
            (50, 626, "Cloud Lab & API Sandbox Access                 1       5,000.00", 10),
            (50, 596, "Subtotal: PKR 50,000.00", 11),
            (50, 579, "Educational Tax (5%): PKR 2,500.00", 11),
            (50, 560, "Total Due: PKR 52,500.00", 12),
            (50, 538, "Payment Status: PAID", 11),
        ],
    )

    # 2. Corporate bulk-seat invoice with tight multi-column spacing & DD/MM/YYYY date
    corp_inv = inv_dir / "inv_2026_1098_overlapping.pdf"
    _write_pdf_lines(
        corp_inv,
        [
            (45, 750, "SkillUp Academy - Corporate Training Invoice", 15),
            (45, 725, "Ref#: INV-2026-1098", 11),
            (45, 708, "Date: 24/11/2026", 11),
            (45, 691, "Client: Beaconhouse Digital Training", 11),
            (45, 660, "Program                             UnitFee     Seats   LineTotal", 10),
            (45, 642, "Enterprise Data Analytics Workshop 25,000.00 6 150,000.00", 10),
            (45, 608, "Grand Total (Exempt): PKR 150,000.00", 12),
            (45, 588, "Payment Status: PENDING", 11),
        ],
    )

    # 3. Standard student enrollment form with [X] checkboxes
    enr_form = frm_dir / "frm_enr_304_standard.pdf"
    _write_pdf_lines(
        enr_form,
        [
            (50, 750, "SkillUp Academy - Student Enrollment Form", 15),
            (50, 725, "Form ID: FRM-ENR-304", 11),
            (50, 708, "Submission Date: 2026-11-20", 11),
            (50, 691, "Full Name: Bilal Mahmood", 11),
            (50, 674, "Student ID: SUA-5190", 11),
            (50, 657, "Selected Track: Applied Generative AI & RAG", 11),
            (50, 634, "[X] Monthly Installment Plan   [ ] Full Upfront", 11),
        ],
    )

    # 4. Misaligned deferral/refund form with written date & blank optional Student ID
    rfd_form = frm_dir / "frm_rfd_089_misaligned.pdf"
    _write_pdf_lines(
        rfd_form,
        [
            (55, 748, "SkillUp Academy - Course Deferral & Refund Request", 14),
            (62, 720, "Ticket Ref: FRM-RFD-089", 11),
            (310, 720, "Filed On: Nov 22, 2026", 11),
            (58, 692, "Student Name: Hina Zafar", 11),
            (340, 692, "Student ID:", 11),
            (60, 664, "Enrolled Course: Backend API Engineering with Python", 11),
            (60, 640, "Reason: Schedule conflict with university exams", 10),
        ],
    )

    # Ground-truth manifest for the 4 known-template baseline documents (21 fields total)
    ground_truth = [
        {
            "file": "samples/invoices/inv_2026_1041_clean.pdf",
            "expected": {
                "invoice_number": "INV-2026-1041",
                "date": "2026-11-18",
                "person_name": "Ayesha Tariq",
                "student_id": "SUA-4821",
                "total_amount": "52,500.00",
                "currency": "PKR",
            },
        },
        {
            "file": "samples/invoices/inv_2026_1098_overlapping.pdf",
            "expected": {
                "invoice_number": "INV-2026-1098",
                "date": "24/11/2026",
                "person_name": "Beaconhouse Digital Training",
                "total_amount": "150,000.00",
                "currency": "PKR",
            },
        },
        {
            "file": "samples/forms/frm_enr_304_standard.pdf",
            "expected": {
                "form_id": "FRM-ENR-304",
                "date": "2026-11-20",
                "person_name": "Bilal Mahmood",
                "student_id": "SUA-5190",
                "track": "Applied Generative AI & RAG",
                "payment_mode": "Monthly Installment Plan",
            },
        },
        {
            "file": "samples/forms/frm_rfd_089_misaligned.pdf",
            "expected": {
                "form_id": "FRM-RFD-089",
                "date": "Nov 22, 2026",
                "person_name": "Hina Zafar",
                "track": "Backend API Engineering with Python",
            },
        },
    ]
    gt_path = SAMPLES_DIR / "ground_truth.json"
    gt_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")

    # Edge-case broken files for operational quarantine testing
    (edge_dir / "empty_invoice.pdf").write_bytes(b"")
    (edge_dir / "corrupted_form.pdf").write_bytes(
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\n%%EOF_CORRUPTED"
    )
    (edge_dir / "notes.txt").write_text(
        "Internal batch notes - do not ingest as PDF.\n", encoding="utf-8"
    )

    # 5. Unseen Holdout Corporate Invoice (parenthesized legal suffix "(Pvt.) Ltd.")
    holdout_inv = HOLDOUT_DIR / "inv_2026_1142_corporate_holdout.pdf"
    _write_pdf_lines(
        holdout_inv,
        [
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
        ],
    )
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
    holdout_gt_path = HOLDOUT_DIR / "holdout_ground_truth.json"
    holdout_gt_path.write_text(json.dumps(holdout_gt, indent=2), encoding="utf-8")

    return {
        "samples_dir": str(SAMPLES_DIR),
        "ground_truth": str(gt_path),
        "holdout_dir": str(HOLDOUT_DIR),
        "holdout_ground_truth": str(holdout_gt_path),
    }


if __name__ == "__main__":
    info = generate_all()
    print(f"Generated SkillUp Academy samples at: {info['samples_dir']}")
    print(f"Generated unseen holdout benchmark at: {info['holdout_dir']}")