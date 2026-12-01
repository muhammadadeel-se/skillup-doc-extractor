import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from generate_samples import generate_all, BASE_DIR
from inspect_samples import inspect_document, measure_dataset


def test_main_path_valid_skillup_samples_and_metrics():
    manifest = generate_all()
    assert len(manifest) == 4

    for item in manifest:
        pdf_path = BASE_DIR / item["file"]
        result = inspect_document(pdf_path)
        assert result["ok"] is True, f"Expected valid PDF for {pdf_path}, got: {result}"
        assert result["page_count"] == 1
        assert result["char_count"] > 100
        assert "skillup academy" in result["text"].lower()

    metrics = measure_dataset()
    assert metrics["ok"] is True
    assert metrics["valid_documents"] == 4
    assert metrics["ground_truth_anchor_rate_pct"] == 100.0


def test_failure_paths_wrong_or_empty_inputs(tmp_path: Path):
    # 1. Missing file
    missing = inspect_document(tmp_path / "does_not_exist.pdf")
    assert missing["ok"] is False
    assert "File not found" in missing["error"]

    # 2. Directory passed instead of file
    directory_res = inspect_document(tmp_path)
    assert directory_res["ok"] is False
    assert "is a directory" in directory_res["error"]

    # 3. Empty 0-byte file
    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")
    empty_res = inspect_document(empty_pdf)
    assert empty_res["ok"] is False
    assert "Empty file" in empty_res["error"]

    # 4. Invalid header / non-PDF bytes with .pdf extension
    corrupt_pdf = tmp_path / "corrupt.pdf"
    corrupt_pdf.write_bytes(b"not-a-valid-pdf-header")
    corrupt_res = inspect_document(corrupt_pdf)
    assert corrupt_res["ok"] is False
    assert "Corrupted or truncated PDF" in corrupt_res["error"]

    # 5. Real generated PDF truncated by cutting the last 200 bytes
    manifest = generate_all()
    valid_pdf_bytes = (BASE_DIR / manifest[0]["file"]).read_bytes()
    assert len(valid_pdf_bytes) > 200

    truncated_pdf = tmp_path / "truncated_invoice.pdf"
    truncated_pdf.write_bytes(valid_pdf_bytes[:-200])
    trunc_res = inspect_document(truncated_pdf)
    assert trunc_res["ok"] is False
    assert "truncated" in trunc_res["error"].lower()

    # 6. Unsupported extension
    wrong_ext = tmp_path / "roster.csv"
    wrong_ext.write_text("student_id,name\nSUA-101,Ali", encoding="utf-8")
    ext_res = inspect_document(wrong_ext)
    assert ext_res["ok"] is False
    assert "Unsupported file format" in ext_res["error"]