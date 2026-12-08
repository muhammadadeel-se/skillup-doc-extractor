import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from accuracy_report import (
    compute_quarantine_worked_example,
    evaluate_ground_truth_accuracy,
    generate_accuracy_report,
    main as accuracy_cli_main,
)
from generate_samples import BASE_DIR, generate_all


def test_main_path_accuracy_report_generation_and_two_metric_split(tmp_path: Path):
    generate_all()

    report_dir = tmp_path / "reports"
    report = generate_accuracy_report(
        manifest_path=BASE_DIR / "samples" / "ground_truth.json",
        batch_dir=BASE_DIR / "samples",
        output_dir=report_dir,
        mode="local",
    )
    assert report["ok"] is True

    # 1. Extraction Quality metric (Ground-Truth Field Accuracy)
    fa = report["field_accuracy"]
    assert fa["documents_total"] == 4
    assert fa["documents_validated"] == 4
    assert fa["documents_quarantined"] == 0
    assert fa["matched_fields"] == "21/21"
    assert fa["accuracy_pct"] == 100.0

    # Per-field & per-doc-type breakdowns cover all expected ground-truth fields
    field_map = {row["field"]: row for row in fa["per_field"]}
    assert field_map["document_id"]["matched"] == 4
    assert field_map["date"]["matched"] == 4
    assert field_map["person_name"]["matched"] == 4
    assert field_map["student_id"]["matched"] == 2
    assert field_map["currency"]["matched"] == 2

    doc_types = {row["doc_type"] for row in fa["per_doc_type"]}
    assert doc_types == {"invoice", "enrollment_form", "refund_form"}

    # 2. Operations Health metric (strictly separated Operational Batch Yield)
    by = report["batch_yield"]
    assert by["total_files"] == 7
    assert by["succeeded"] == 4
    assert by["quarantined"] == 3
    assert by["unhandled_crashes"] == 0
    assert by["yield_pct"] == 57.1
    assert by["error_breakdown"] == {
        "EMPTY_OR_CORRUPT_PDF": 2,
        "UNSUPPORTED_FILE_TYPE": 1,
    }

    # 3. Code-computed worked example matches exact denominator arithmetic
    ex = report["worked_quarantine_example"]
    assert ex["ok"] is True
    k = ex["quarantined_doc_expected_fields"]
    assert ex["baseline_expected"] == 21
    assert ex["after_quarantine_expected"] == 21
    assert ex["after_quarantine_matched"] == 21 - k
    assert ex["after_quarantine_accuracy_pct"] == round(((21 - k) / 21) * 100, 1)

    # 4. Exported JSON and Markdown reports exist and contain both headline numbers
    json_path = report_dir / "accuracy_report.json"
    md_path = report_dir / "accuracy_report.md"
    assert json_path.exists()
    assert md_path.exists()

    md_text = md_path.read_text(encoding="utf-8")
    assert "21/21" in md_text
    assert "4 / 7" in md_text
    assert "57.1%" in md_text
    assert ex["formula"] in md_text

    # 5. CLI invocation exits 0 cleanly
    cli_dir = tmp_path / "cli_reports"
    exit_code = accuracy_cli_main(["--out", str(cli_dir), "--mode", "local"])
    assert exit_code == 0
    assert (cli_dir / "accuracy_report.md").exists()


def test_failure_paths_quarantined_ground_truth_denominator_and_bad_inputs(tmp_path: Path):
    generate_all()
    manifest_path = BASE_DIR / "samples" / "ground_truth.json"

    # 1. Quarantined ground-truth document scores 0 out of its expected fields (no survivorship bias)
    first_doc_rel = "samples/invoices/inv_2026_1041_clean.pdf"
    degraded = evaluate_ground_truth_accuracy(
        manifest_path=manifest_path,
        mode="local",
        simulated_quarantine_files={first_doc_rel},
    )
    assert degraded["ok"] is True
    assert degraded["documents_total"] == 4
    assert degraded["documents_validated"] == 3
    assert degraded["documents_quarantined"] == 1
    assert degraded["expected"] == 21  # Denominator does NOT shrink

    quarantined_entry = next(
        d for d in degraded["per_document"] if d["file"] == first_doc_rel
    )
    assert quarantined_entry["status"] == "quarantined"
    assert quarantined_entry["error_code"] == "BUSINESS_RULE_VIOLATION"
    assert quarantined_entry["matched"] == 0
    assert quarantined_entry["expected"] == 6
    assert degraded["matched"] == 15
    assert degraded["matched_fields"] == "15/21"
    assert degraded["accuracy_pct"] == 71.4

    worked = compute_quarantine_worked_example(manifest_path=manifest_path, mode="local")
    assert worked["formula"] == "(21 - 6) / 21 = 15 / 21 (71.4%)"

    # 2. Empty string, whitespace, and None manifest paths fail cleanly without crashing
    for bad_path in ("", "   ", None):
        res = evaluate_ground_truth_accuracy(manifest_path=bad_path, mode="local")
        assert res["ok"] is False
        assert "empty" in res["error"].lower()

    # 3. Missing manifest file returns a clear message
    missing_res = evaluate_ground_truth_accuracy(
        manifest_path=tmp_path / "does_not_exist.json", mode="local"
    )
    assert missing_res["ok"] is False
    assert "not found" in missing_res["error"].lower()

    # 4. Corrupted JSON manifest & empty [] manifest do not crash with JSONDecodeError / ZeroDivisionError
    corrupt_manifest = tmp_path / "corrupt_gt.json"
    corrupt_manifest.write_text("{not valid json", encoding="utf-8")
    corrupt_res = evaluate_ground_truth_accuracy(manifest_path=corrupt_manifest, mode="local")
    assert corrupt_res["ok"] is False
    assert "parse" in corrupt_res["error"].lower()

    empty_list_manifest = tmp_path / "empty_gt.json"
    empty_list_manifest.write_text("[]", encoding="utf-8")
    empty_list_res = evaluate_ground_truth_accuracy(manifest_path=empty_list_manifest, mode="local")
    assert empty_list_res["ok"] is False
    assert "non-empty" in empty_list_res["error"].lower()

    # 5. CLI handles missing manifest and failing --min-accuracy threshold with exit code 1
    assert accuracy_cli_main(["--manifest", str(tmp_path / "missing.json")]) == 1
    assert (
        accuracy_cli_main(
            ["--manifest", str(manifest_path), "--out", str(tmp_path / "gate"), "--min-accuracy", "105.0"]
        )
        == 1
    )