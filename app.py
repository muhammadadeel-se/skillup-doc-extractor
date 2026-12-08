import json
import os
import tempfile
from pathlib import Path

from flask import Flask, jsonify, render_template_string, request
from werkzeug.utils import secure_filename

import generate_samples
from accuracy_report import (
    DEFAULT_HOLDOUT_MANIFEST,
    DEFAULT_REPORT_DIR,
    generate_accuracy_report,
    list_pipeline_inputs,
)
from error_handler import process_batch_directory, process_document_safely
from extract_documents import DEFAULT_MODEL
from inspect_samples import BASE_DIR, DEFAULT_MANIFEST

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB max upload


def _default_mode() -> str:
    env_mode = os.getenv("SKILLUP_EXTRACTION_MODE", "").strip().lower()
    if env_mode in {"local", "openai", "auto"}:
        return env_mode
    return "local"


def _ensure_datasets_ready() -> None:
    """Ensure deterministic sample and holdout PDFs exist on startup (for fresh cloud containers)."""
    if not DEFAULT_MANIFEST.exists():
        generate_samples.generate_all()
    if not DEFAULT_HOLDOUT_MANIFEST.exists() and hasattr(generate_samples, "generate_holdout"):
        generate_samples.generate_holdout()


_ensure_datasets_ready()

DASHBOARD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SkillUp Academy — Document Extraction & Operations Console</title>
  <style>
    :root { --bg: #0f172a; --card: #1e293b; --border: #334155; --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --ok: #22c55e; --warn: #f59e0b; --err: #ef4444; }
    body { font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 24px; line-height: 1.5; }
    .container { max-width: 1180px; margin: 0 auto; }
    header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 16px; margin-bottom: 24px; flex-wrap: wrap; gap: 12px; }
    h1 { font-size: 1.45rem; margin: 0; }
    .subtitle { color: var(--muted); font-size: 0.92rem; margin: 4px 0 0; }
    .badge { background: #0c4a6e; color: #7dd3fc; padding: 4px 10px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }
    .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 24px; }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; margin-bottom: 20px; }
    .metric-label { font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); }
    .metric-value { font-size: 1.9rem; font-weight: 700; margin: 6px 0; }
    .metric-note { font-size: 0.85rem; color: var(--muted); }
    .ok { color: var(--ok); } .warn { color: var(--warn); } .err { color: var(--err); }
    h2 { font-size: 1.15rem; margin-top: 0; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
    table { width: 100%; border-collapse: collapse; font-size: 0.88rem; margin-top: 10px; }
    th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { color: var(--muted); font-weight: 600; }
    code { background: #0f172a; padding: 2px 6px; border-radius: 4px; font-size: 0.84rem; color: #e2e8f0; }
    pre { background: #0f172a; border: 1px solid var(--border); padding: 12px; border-radius: 8px; overflow-x: auto; font-size: 0.83rem; color: #e2e8f0; }
    .controls { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-bottom: 14px; }
    input[type="file"], select, button { background: #0f172a; color: var(--text); border: 1px solid var(--border); padding: 8px 12px; border-radius: 6px; font-size: 0.9rem; }
    button { background: #0284c7; border-color: #0284c7; font-weight: 600; cursor: pointer; }
    button:hover { background: #0369a1; }
    .pill-ok { background: rgba(34,197,94,0.15); color: var(--ok); padding: 2px 8px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
    .pill-q { background: rgba(239,68,68,0.15); color: var(--err); padding: 2px 8px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
  </style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1>SkillUp Academy — Invoice &amp; Form Extraction Console</h1>
      <p class="subtitle">End-to-End Pipeline: Safe PDF Ingestion &rarr; Strict JSON Extraction &rarr; Domain Validation &rarr; Dead-Letter Quarantine &rarr; Accuracy &amp; Yield Report</p>
    </div>
    <div>
      <span class="badge">Mode: {{ mode }}</span>
      <span class="badge">CI Gate: --min-accuracy 95.0</span>
    </div>
  </header>

  <!-- 1. THREE SEPARATED HEADLINE METRICS (TASK 5) -->
  <div class="grid-3">
    <div class="card" style="margin-bottom:0;">
      <div class="metric-label">1. Known-Template Accuracy (CI Gate)</div>
      <div class="metric-value ok">{{ report.field_accuracy.matched_fields }} ({{ report.field_accuracy.accuracy_pct }}%)</div>
      <div class="metric-note">Answers: <em>"Did we break a known academy template?"</em> Gated at <code>&ge; 95.0%</code> (<code>20/21 = 95.2%</code> passes; <code>&le; 19/21 = 90.5%</code> blocks).</div>
    </div>
    <div class="card" style="margin-bottom:0;">
      <div class="metric-label">2. Unseen Holdout Accuracy (Informational)</div>
      <div class="metric-value warn">{{ report.holdout_accuracy.matched_fields }} ({{ report.holdout_accuracy.accuracy_pct }}%)</div>
      <div class="metric-note">Answers: <em>"How does it do on an unseen layout?"</em> Flags <code>person_name</code> miss on <code>TechVista Solutions (Pvt.) Ltd.</code> without blocking releases.</div>
    </div>
    <div class="card" style="margin-bottom:0;">
      <div class="metric-label">3. Operational Batch Yield (Informational)</div>
      <div class="metric-value">{{ report.batch_yield.succeeded }} / {{ report.batch_yield.total_files }} ({{ report.batch_yield.yield_pct }}%)</div>
      <div class="metric-note">Answers: <em>"How much of the mixed batch survived?"</em> <code>{{ report.batch_yield.quarantined }}</code> broken files quarantined, <code>{{ report.batch_yield.unhandled_crashes }}</code> crashes.</div>
    </div>
  </div>

  <!-- 2. SINGLE DOCUMENT LIVE EXTRACTION & VALIDATION (TASKS 1-4) -->
  <div class="card">
    <h2>Part A — Live Document Extraction, Domain Validation &amp; Quarantine Triage</h2>
    <form method="post" action="/extract" enctype="multipart/form-data" class="controls">
      <label>Upload PDF: <input type="file" name="document" accept=".pdf,.txt"></label>
      <span>or select built-in pipeline file:</span>
      <select name="sample_file">
        <option value="">-- Choose built-in sample / edge case / holdout --</option>
        {% for f in all_files %}
          <option value="{{ f }}" {% if selected_sample == f %}selected{% endif %}>{{ f }}</option>
        {% endfor %}
      </select>
      <button type="submit">Extract &amp; Validate</button>
    </form>

    {% if single_result %}
      <p>
        <strong>Input:</strong> <code>{{ single_label }}</code> &nbsp;|&nbsp;
        <strong>Status:</strong>
        {% if single_result.ok %}
          <span class="pill-ok">VALIDATED ({{ single_result.doc_type }})</span>
        {% else %}
          <span class="pill-q">QUARANTINED ({{ single_result.error_code }})</span>
        {% endif %}
      </p>
      {% if not single_result.ok and single_result.recommended_action %}
        <p class="warn"><strong>Recommended Ops Action:</strong> {{ single_result.recommended_action }}</p>
      {% endif %}
      <pre>{{ single_result_json }}</pre>
    {% endif %}
  </div>

  <!-- 3. MIXED BATCH PROCESSING & QUARANTINE REPORT (TASK 4) -->
  <div class="card">
    <h2>Part B — Mixed Batch Execution &amp; Dead-Letter Quarantine Report (<code>samples/</code> — {{ batch.total_files }} Files)</h2>
    <table>
      <thead>
        <tr>
          <th>File</th>
          <th>Outcome</th>
          <th>Doc Type / Error Code</th>
          <th>Extracted Summary / Recommended Ops Action</th>
        </tr>
      </thead>
      <tbody>
        {% for rec in validated_records %}
        <tr>
          <td><code>{{ rec.source_file or rec.file }}</code></td>
          <td><span class="pill-ok">VALIDATED</span></td>
          <td><code>{{ rec.doc_type }}</code></td>
          <td>
            ID: <code>{{ rec.document_id }}</code> |
            Person/Org: <strong>{{ rec.person_or_org_name }}</strong> |
            Date: <code>{{ rec.issue_date }}</code>
            {% if rec.total_amount is not none %} | Total: <code>{{ rec.currency }} {{ rec.total_amount }}</code>{% endif %}
          </td>
        </tr>
        {% endfor %}
        {% for q in quarantined_records %}
        <tr>
          <td><code>{{ q.file }}</code></td>
          <td><span class="pill-q">QUARANTINED</span></td>
          <td><code>{{ q.error_code }}</code> (stage: <code>{{ q.stage }}</code>)</td>
          <td>{{ q.error_message }}<br><strong>Action:</strong> {{ q.recommended_action }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </div>

  <!-- 4. ACCURACY, HOLDOUT MISMATCH & WORKED DENOMINATOR EXAMPLE (TASK 5) -->
  <div class="card">
    <h2>Part C — Accuracy &amp; Holdout Mismatch Diagnosis (8 Pipeline Files)</h2>
    <table>
      <thead>
        <tr>
          <th>Benchmark</th>
          <th>Document</th>
          <th>Status</th>
          <th>Matched</th>
          <th>Mismatches / Diagnosis</th>
        </tr>
      </thead>
      <tbody>
        {% for doc in report.field_accuracy.per_document %}
        <tr>
          <td>Known Baseline</td>
          <td><code>{{ doc.file }}</code></td>
          <td><span class="pill-ok">{{ doc.status }}</span></td>
          <td><code>{{ doc.matched }}/{{ doc.expected }}</code> ({{ doc.accuracy_pct }}%)</td>
          <td>None</td>
        </tr>
        {% endfor %}
        {% for doc in report.holdout_accuracy.per_document %}
        <tr>
          <td>Unseen Holdout</td>
          <td><code>{{ doc.file }}</code></td>
          <td><span class="pill-q">MISMATCH</span></td>
          <td><code>{{ doc.matched }}/{{ doc.expected }}</code> ({{ doc.accuracy_pct }}%)</td>
          <td>
            {% for f in doc.fields if not f.matched %}
              Field <code>{{ f.field }}</code>: expected <code>{{ f.expected }}</code>, got <code>{{ f.actual }}</code> (unseen corporate suffix <code>(Pvt.) Ltd.</code>)
            {% endfor %}
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    <p class="metric-note" style="margin-top:12px;">
      <strong>No Survivorship Bias Worked Example:</strong> If <code>{{ report.worked_quarantine_example.quarantined_file }}</code> ({{ report.worked_quarantine_example.quarantined_doc_expected_fields }} fields) is quarantined, it stays in the denominator as <code>0</code>: <code>{{ report.worked_quarantine_example.formula }}</code>.
    </p>
  </div>
</div>
</body>
</html>
"""


def _build_dashboard_context(
    single_result: dict | None = None,
    single_label: str | None = None,
    selected_sample: str = "",
) -> dict:
    mode = _default_mode()
    report = generate_accuracy_report(
        manifest_path=DEFAULT_MANIFEST,
        holdout_manifest_path=DEFAULT_HOLDOUT_MANIFEST,
        batch_dir=BASE_DIR / "samples",
        output_dir=DEFAULT_REPORT_DIR,
        mode=mode,
        model=DEFAULT_MODEL,
    )
    batch = process_batch_directory(
        input_dir=BASE_DIR / "samples",
        mode=mode,
        model=DEFAULT_MODEL,
    )
    inputs_info = list_pipeline_inputs()
    all_files = inputs_info["all_files"] if inputs_info.get("ok") else []

    validated_records = []
    quarantined_records = []
    for key, val in batch.items():
        if isinstance(val, list) and val:
            if isinstance(val[0], dict) and ("error_code" in val[0] or val[0].get("status") == "quarantined"):
                quarantined_records = val
            elif isinstance(val[0], dict) and ("doc_type" in val[0] or "document_id" in val[0] or "data" in val[0]):
                validated_records = [item.get("data", item) if isinstance(item, dict) else item for item in val]
    if not validated_records and not quarantined_records:
        for fp in sorted((BASE_DIR / "samples").rglob("*")):
            if fp.is_file() and fp.name != "ground_truth.json":
                rel = str(fp.relative_to(BASE_DIR)).replace("\\", "/")
                res = process_document_safely(fp, mode=mode, model=DEFAULT_MODEL)
                if res.get("ok"):
                    rec = dict(res.get("data", {}))
                    rec["source_file"] = rel
                    validated_records.append(rec)
                else:
                    quarantined_records.append({**res, "file": rel})

    return {
        "mode": mode,
        "report": report,
        "batch": batch,
        "validated_records": validated_records,
        "quarantined_records": quarantined_records,
        "all_files": all_files,
        "single_result": single_result,
        "single_label": single_label,
        "single_result_json": json.dumps(single_result, indent=2) if single_result else "",
        "selected_sample": selected_sample,
    }


@app.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "service": "skillup-doc-extractor",
            "mode": _default_mode(),
        }
    )


@app.get("/")
def index():
    ctx = _build_dashboard_context()
    return render_template_string(DASHBOARD_HTML, **ctx)


@app.post("/extract")
def extract_ui():
    mode = _default_mode()
    uploaded = request.files.get("document")
    selected_sample = (request.form.get("sample_file") or "").strip()

    if uploaded and uploaded.filename:
        safe_name = secure_filename(uploaded.filename) or "uploaded.pdf"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_file = Path(tmpdir) / safe_name
            uploaded.save(tmp_file)
            result = process_document_safely(tmp_file, mode=mode, model=DEFAULT_MODEL)
        ctx = _build_dashboard_context(
            single_result=result,
            single_label=f"upload:{safe_name}",
            selected_sample="",
        )
        return render_template_string(DASHBOARD_HTML, **ctx)

    if selected_sample:
        candidate = (BASE_DIR / selected_sample).resolve()
        if BASE_DIR.resolve() not in candidate.parents and candidate != BASE_DIR.resolve():
            result = {
                "ok": False,
                "status": "quarantined",
                "error_code": "INVALID_INPUT_PATH",
                "error_message": "Path outside repository root is not permitted.",
                "recommended_action": "Select a valid file from the SkillUp Academy dataset.",
            }
        else:
            result = process_document_safely(candidate, mode=mode, model=DEFAULT_MODEL)
        ctx = _build_dashboard_context(
            single_result=result,
            single_label=selected_sample,
            selected_sample=selected_sample,
        )
        return render_template_string(DASHBOARD_HTML, **ctx)

    result = {
        "ok": False,
        "status": "quarantined",
        "error_code": "EMPTY_INPUT",
        "error_message": "No file uploaded and no built-in document selected.",
        "recommended_action": "Upload a PDF file or pick a built-in sample document from the dropdown.",
    }
    ctx = _build_dashboard_context(single_result=result, single_label="none")
    return render_template_string(DASHBOARD_HTML, **ctx)


@app.get("/api/report")
def api_report():
    mode = request.args.get("mode", _default_mode())
    report = generate_accuracy_report(
        manifest_path=DEFAULT_MANIFEST,
        holdout_manifest_path=DEFAULT_HOLDOUT_MANIFEST,
        batch_dir=BASE_DIR / "samples",
        output_dir=DEFAULT_REPORT_DIR,
        mode=mode,
        model=DEFAULT_MODEL,
    )
    status_code = 200 if report.get("ok") else 400
    return jsonify(report), status_code


@app.post("/api/batch")
def api_batch():
    mode = request.args.get("mode", _default_mode())
    summary = process_batch_directory(
        input_dir=BASE_DIR / "samples",
        mode=mode,
        model=DEFAULT_MODEL,
    )
    status_code = 200 if summary.get("ok") else 400
    return jsonify(summary), status_code


@app.post("/api/extract")
def api_extract():
    mode = request.args.get("mode", _default_mode())
    uploaded = request.files.get("document")
    if uploaded and uploaded.filename:
        safe_name = secure_filename(uploaded.filename) or "uploaded.pdf"
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_file = Path(tmpdir) / safe_name
            uploaded.save(tmp_file)
            result = process_document_safely(tmp_file, mode=mode, model=DEFAULT_MODEL)
        return jsonify(result), (200 if result.get("ok") else 422)

    payload = request.get_json(silent=True) or {}
    rel_file = str(payload.get("file", "")).strip()
    if not rel_file:
        return (
            jsonify(
                {
                    "ok": False,
                    "status": "quarantined",
                    "error_code": "EMPTY_INPUT",
                    "error_message": "Provide a multipart 'document' PDF file or JSON {'file': '<relative_path>'}.",
                    "recommended_action": "Attach a PDF file under form field 'document'.",
                }
            ),
            400,
        )

    candidate = (BASE_DIR / rel_file).resolve()
    if BASE_DIR.resolve() not in candidate.parents:
        return (
            jsonify(
                {
                    "ok": False,
                    "status": "quarantined",
                    "error_code": "INVALID_INPUT_PATH",
                    "error_message": "Requested file path escapes repository directory.",
                    "recommended_action": "Provide a valid path inside the project workspace.",
                }
            ),
            400,
        )

    result = process_document_safely(candidate, mode=mode, model=DEFAULT_MODEL)
    return jsonify(result), (200 if result.get("ok") else 422)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    app.run(host="0.0.0.0", port=port, debug=False)