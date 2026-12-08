import io
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import app
from generate_samples import BASE_DIR, generate_all, generate_holdout


def test_deploy_web_console_and_api_end_to_end():
    generate_all()
    generate_holdout()
    client = app.test_client()

    # 1. Health endpoint
    health_res = client.get("/health")
    assert health_res.status_code == 200
    health_data = health_res.get_json()
    assert health_data["status"] == "ok"
    assert health_data["service"] == "skillup-doc-extractor"

    # 2. Main dashboard renders all 3 separated metrics and all main sections
    home_res = client.get("/")
    assert home_res.status_code == 200
    html = home_res.get_data(as_text=True)
    assert "SkillUp Academy" in html
    assert "21/21 (100.0%)" in html
    assert "4/5 (80.0%)" in html
    assert "4 / 7 (57.1%)" in html
    assert "TechVista Solutions (Pvt.) Ltd." in html

    # 3. API report endpoint returns full JSON report
    rep_res = client.get("/api/report?mode=local")
    assert rep_res.status_code == 200
    rep_json = rep_res.get_json()
    assert rep_json["ok"] is True
    assert rep_json["field_accuracy"]["accuracy_pct"] == 100.0
    assert rep_json["holdout_accuracy"]["accuracy_pct"] == 80.0

    # 4. API batch endpoint processes all 7 mixed samples without crashing
    batch_res = client.post("/api/batch?mode=local")
    assert batch_res.status_code == 200
    batch_json = batch_res.get_json()
    assert batch_json["total_files"] == 7
    assert batch_json["succeeded"] == 4
    assert batch_json["quarantined"] == 3
    assert batch_json["unhandled_crashes"] == 0

    # 5. API extract endpoint succeeds on valid PDF upload
    clean_pdf = (BASE_DIR / "samples" / "invoices" / "inv_2026_1041_clean.pdf").read_bytes()
    ok_upload = client.post(
        "/api/extract?mode=local",
        data={"document": (io.BytesIO(clean_pdf), "inv_2026_1041_clean.pdf")},
        content_type="multipart/form-data",
    )
    assert ok_upload.status_code == 200
    ok_payload = ok_upload.get_json()
    assert ok_payload["ok"] is True
    assert ok_payload["data"]["document_id"] == "INV-2026-1041"

    # 6. Failure path: empty 0-byte upload returns 422 quarantined without crashing
    bad_upload = client.post(
        "/api/extract?mode=local",
        data={"document": (io.BytesIO(b""), "empty_upload.pdf")},
        content_type="multipart/form-data",
    )
    assert bad_upload.status_code == 422
    bad_payload = bad_upload.get_json()
    assert bad_payload["ok"] is False
    assert bad_payload["error_code"] == "EMPTY_OR_CORRUPT_PDF"


def test_handover_and_runbook_artifacts_complete_with_no_placeholders():
    required_files = [
        BASE_DIR / "Procfile",
        BASE_DIR / ".env.example",
        BASE_DIR / "RUNBOOK.md",
        BASE_DIR / "HANDOVER.md",
        BASE_DIR / "README.md",
    ]
    forbidden_markers = ("TODO", "FIXME", "lorem ipsum", "TBD")

    for file_path in required_files:
        assert file_path.exists(), f"Missing required handover file: {file_path}"
        content = file_path.read_text(encoding="utf-8")
        assert len(content.strip()) > 0
        for marker in forbidden_markers:
            assert marker.lower() not in content.lower(), f"Found placeholder '{marker}' in {file_path.name}"

    runbook_text = (BASE_DIR / "RUNBOOK.md").read_text(encoding="utf-8")
    assert "2 AM CI Gate Failure Triage" in runbook_text
    assert "--min-accuracy 95.0" in runbook_text

    handover_text = (BASE_DIR / "HANDOVER.md").read_text(encoding="utf-8")
    assert "temporary workaround" in handover_text.lower()
    assert "v2" in handover_text.lower()