import copy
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
    list_pipeline_inputs,
    main as accuracy_cli_main,
)
from generate_samples import BASE_DIR, generate_all, generate_holdout
from inspect_samples import inspect_document


def test_main_path_accuracy_report_holdout_and_three_metric_split(tmp_path: Path):
    generate_all()
    generate_holdout()

    # 0. Input discovery lists all 8 files (4 known templates + 3 edge cases + 1 holdout)
    listed = list_pipeline_inputs()
    assert listed["ok"] is True
    assert listed["total_unique_files"] == 8
    assert len(listed["known_templates"]) == 4
    assert len(listed["edge_cases"]) == 3
    assert len(listed["holdout_files"]) == 1
    assert accuracy_cli_main(["--list-inputs"]) == 0

    report_dir = tmp_path / "reports"
    report = generate_accuracy_report(
        manifest_path=BASE_DIR / "samples" / "ground_truth.json",
        holdout_manifest_path=BASE_DIR / "holdout" / "holdout_ground_truth.json",
        batch_dir=BASE_DIR / "samples",
        output_dir=report_dir,
        mode="local",
    )
    assert report["ok"] is True

    # 1. Known-Template Regression Baseline (21/21 = 100.0%)
    fa = report["field_accuracy"]
    assert fa["documents_total"] == 4
    assert fa["documents_validated"] == 4
    assert fa["documents_quarantined"] == 0
    assert fa["matched_fields"] == "21/21"
    assert fa["accuracy_pct"] == 100.0

    # 2. Unseen Holdout Set (4/5 = 80.0%) with genuine person_name mismatch verified against PDF text
    ho = report["holdout_accuracy"]
    assert ho is not None
    assert ho["documents_total"] == 1
    assert ho["documents_validated"] == 1
    assert ho["matched_fields"] == "4/5"
    assert ho["accuracy_pct"] == 80.0

    holdout_doc = ho["per_document"][0]
    assert holdout_doc["file"] == "holdout/inv_2026_1142_corporate_holdout.pdf"
    assert holdout_doc["mismatches"] == ["person_name"]

    person_row = next(f for f in holdout_doc["fields"] if f["field"] == "person_name")
    holdout_pdf_path = BASE_DIR / "holdout" / "inv_2026_1142_corporate_holdout.pdf"
    inspected_pdf = inspect_document(holdout_pdf_path)
    assert inspected_pdf["ok"] is True

    # Verify expected ground-truth label against the PDF's own extracted text AND verify extractor miss
    assert person_row["expected"] == "TechVista Solutions (Pvt.) Ltd."
    assert person_row["expected"] in inspected_pdf["text"]
    assert person_row["actual"] == "Unknown"
    assert person_row["matched"] is False

    # 3. Operations Health metric (strictly separated Operational Batch Yield)
    by = report["batch_yield"]
    assert by["total_files"] == 7
    assert by["succeeded"] == 4
    assert by["quarantined"] == 3
    assert by["unhandled_crashes"] == 0
    assert by["yield_pct"] == 57.1

    # 4. Code-computed worked example matches exact denominator arithmetic
    ex = report["worked_quarantine_example"]
    assert ex["ok"] is True
    assert ex["formula"] == "(21 - 6) / 21 = 15 / 21 (71.4%)"

    # 5. Exported JSON and Markdown reports exist and contain all separated metrics + mismatch row
    json_path = report_dir / "accuracy_report.json"
    md_path = report_dir / "accuracy_report.md"
    assert json_path.exists()
    assert md_path.exists()

    md_text = md_path.read_text(encoding="utf-8")
    assert "21/21" in md_text
    assert "4/5" in md_text
    assert "80.0%" in md_text
    assert "4 / 7" in md_text
    assert "57.1%" in md_text
    assert "`TechVista Solutions (Pvt.) Ltd.` | `Unknown`" in md_text

    # 6. CLI invocation exits 0 cleanly with --min-accuracy 95.0 gate (holdout 80% & yield 57.1% do not block)
    cli_dir = tmp_path / "cli_reports"
    exit_code = accuracy_cli_main(["--out", str(cli_dir), "--mode", "local", "--min-accuracy", "95.0"])
    assert exit_code == 0
    assert (cli_dir / "accuracy_report.md").exists()


def test_failure_paths_gate_blocks_on_miss_and_quarantine_denominator(tmp_path: Path, capsys):
    generate_all()
    generate_holdout()
    manifest_path = BASE_DIR / "samples" / "ground_truth.json"

    # 1. CI Gate failure path: manifest with a deliberately wrong expected value forces a real miss (20/21 = 95.2%)
    # and running --min-accuracy 100.0 against that report exits non-zero (1)
    raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = raw_manifest["documents"] if isinstance(raw_manifest, dict) else raw_manifest

    one_miss_entries = copy.deepcopy(entries)
    one_miss_entries[0]["expected"]["person_name"] = "Deliberate Wrong Expected Name"
    one_miss_manifest = tmp_path / "one_miss_gt.json"
    one_miss_manifest.write_text(json.dumps(one_miss_entries, indent=2), encoding="utf-8")

    miss_eval = evaluate_ground_truth_accuracy(manifest_path=one_miss_manifest, mode="local")
    assert miss_eval["ok"] is True
    assert miss_eval["matched_fields"] == "20/21"
    assert miss_eval["accuracy_pct"] == 95.2

    capsys.readouterr()
    gate_exit_100 = accuracy_cli_main(
        [
            "--manifest",
            str(one_miss_manifest),
            "--out",
            str(tmp_path / "gate_100"),
            "--mode",
            "local",
            "--min-accuracy",
            "100.0",
        ]
    )
    gate_out_100 = capsys.readouterr().out
    assert gate_exit_100 == 1
    assert "[ERROR]" in gate_out_100
    assert "95.2%" in gate_out_100
    assert "100.0%" in gate_out_100

    # Also verify ship-level --min-accuracy 95.0 blocks when 2 fields miss (19/21 = 90.5%)
    two_miss_entries = copy.deepcopy(one_miss_entries)
    two_miss_entries[1]["expected"]["currency"] = "USD"
    two_miss_manifest = tmp_path / "two_miss_gt.json"
    two_miss_manifest.write_text(json.dumps(two_miss_entries, indent=2), encoding="utf-8")

    gate_exit_95 = accuracy_cli_main(
        [
            "--manifest",
            str(two_miss_manifest),
            "--out",
            str(tmp_path / "gate_95"),
            "--mode",
            "local",
            "--min-accuracy",
            "95.0",
        ]
    )
    assert gate_exit_95 == 1

    # 2. Quarantined ground-truth document scores 0 out of its expected fields (no survivorship bias)
    baseline = evaluate_ground_truth_accuracy(manifest_path=manifest_path, mode="local")
    assert baseline["ok"] is True
    first_doc = baseline["per_document"][0]
    first_doc_rel = first_doc["file"]
    first_doc_fields = first_doc["expected"]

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
    assert quarantined_entry["expected"] == first_doc_fields
    assert degraded["matched"] == 21 - first_doc_fields
    assert degraded["matched_fields"] == f"{21 - first_doc_fields}/21"
    assert degraded["accuracy_pct"] == round(((21 - first_doc_fields) / 21) * 100, 1)

    worked = compute_quarantine_worked_example(manifest_path=manifest_path, mode="local")
    assert worked["ok"] is True
    assert worked["after_quarantine_expected"] == 21

    # 3. Empty string, whitespace, and None manifest paths fail cleanly without crashing
    for bad_path in ("", "   ", None):
        res = evaluate_ground_truth_accuracy(manifest_path=bad_path, mode="local")
        assert res["ok"] is False
        assert "empty" in res["error"].lower()

    # 4. Missing manifest file returns a clear message
    missing_res = evaluate_ground_truth_accuracy(
        manifest_path=tmp_path / "does_not_exist.json", mode="local"
    )
    assert missing_res["ok"] is False
    assert "not found" in missing_res["error"].lower()

    # 5. Corrupted JSON manifest & empty [] manifest do not crash with JSONDecodeError / ZeroDivisionError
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

    # 6. CLI handles missing manifest cleanly with exit code 1
    assert accuracy_cli_main(["--manifest", str(tmp_path / "missing.json")]) == 1