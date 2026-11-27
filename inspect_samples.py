import json
import logging
import sys
import warnings
from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import PdfReadError

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SAMPLES_DIR = BASE_DIR / "samples"
DEFAULT_MANIFEST = DEFAULT_SAMPLES_DIR / "ground_truth.json"
SUPPORTED_EXTENSIONS = {".pdf"}


class _WarningCaptureHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


def inspect_document(file_path: str | Path) -> dict:
    """Safely inspect a PDF document and return structured diagnostics or a clear error."""
    path = Path(file_path)

    if not path.exists():
        return {
            "ok": False,
            "file": str(path),
            "error": f"File not found: '{path}'. Check the path and try again.",
        }

    if path.is_dir():
        return {
            "ok": False,
            "file": str(path),
            "error": f"Expected a PDF file, but '{path}' is a directory.",
        }

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return {
            "ok": False,
            "file": str(path),
            "error": f"Unsupported file format '{path.suffix}'. Only .pdf documents are accepted.",
        }

    if path.stat().st_size == 0:
        return {
            "ok": False,
            "file": str(path),
            "error": f"Empty file: '{path.name}' is 0 bytes and cannot be parsed.",
        }

    pypdf_logger = logging.getLogger("pypdf")
    handler = _WarningCaptureHandler()
    prev_propagate = pypdf_logger.propagate
    pypdf_logger.propagate = False
    pypdf_logger.addHandler(handler)

    try:
        with warnings.catch_warnings(record=True) as caught_warnings:
            warnings.simplefilter("always")
            reader = PdfReader(str(path), strict=True)
            pages_text = [(page.extract_text() or "").strip() for page in reader.pages]
    except (PdfReadError, Exception) as exc:
        return {
            "ok": False,
            "file": str(path),
            "error": f"Corrupted or unreadable PDF '{path.name}': {exc}",
        }
    finally:
        pypdf_logger.removeHandler(handler)
        pypdf_logger.propagate = prev_propagate

    warning_msgs = handler.messages + [str(w.message) for w in caught_warnings]
    if warning_msgs:
        return {
            "ok": False,
            "file": str(path),
            "error": f"Corrupted or truncated PDF '{path.name}': {warning_msgs[0]}",
        }

    full_text = "\n".join(t for t in pages_text if t)
    if not full_text:
        return {
            "ok": False,
            "file": str(path),
            "error": f"No extractable text found in '{path.name}' (blank page or image-only scan).",
        }

    return {
        "ok": True,
        "file": str(path),
        "page_count": len(reader.pages),
        "char_count": len(full_text),
        "word_count": len(full_text.split()),
        "text": full_text,
        "preview": full_text[:140].replace("\n", " "),
    }


def measure_dataset(manifest_path: Path = DEFAULT_MANIFEST) -> dict:
    """Measure extraction completeness and ground-truth field visibility across all SkillUp samples."""
    if not manifest_path.exists():
        return {
            "ok": False,
            "error": f"Manifest not found at '{manifest_path}'. Run 'python generate_samples.py' first.",
        }

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    per_doc = []
    total_chars = 0
    total_expected_fields = 0
    total_visible_fields = 0

    for entry in manifest:
        pdf_path = BASE_DIR / entry["file"]
        res = inspect_document(pdf_path)
        expected_values = [str(v) for v in entry["expected"].values() if v is not None]

        if res["ok"]:
            total_chars += res["char_count"]
            visible = sum(1 for val in expected_values if val in res["text"])
        else:
            visible = 0

        total_expected_fields += len(expected_values)
        total_visible_fields += visible
        per_doc.append(
            {
                "file": entry["file"],
                "doc_type": entry["doc_type"],
                "layout_note": entry["layout_note"],
                "ok": res["ok"],
                "chars": res.get("char_count", 0),
                "visible_fields": f"{visible}/{len(expected_values)}",
            }
        )

    anchor_rate = (
        round((total_visible_fields / total_expected_fields) * 100, 1)
        if total_expected_fields
        else 0.0
    )

    return {
        "ok": True,
        "documents_checked": len(manifest),
        "valid_documents": sum(1 for d in per_doc if d["ok"]),
        "avg_chars_per_doc": round(total_chars / len(manifest), 1) if manifest else 0.0,
        "ground_truth_anchor_rate_pct": anchor_rate,
        "details": per_doc,
    }


def main(args: list[str]) -> int:
    if args:
        has_failures = False
        for target in args:
            result = inspect_document(target)
            if result["ok"]:
                print(
                    f"[OK]    {result['file']} | pages={result['page_count']} "
                    f"| chars={result['char_count']} | words={result['word_count']}"
                )
            else:
                has_failures = True
                print(f"[ERROR] {result['error']}")
        return 1 if has_failures else 0

    summary = measure_dataset()
    if not summary["ok"]:
        print(f"[ERROR] {summary['error']}")
        return 1

    print("=== SkillUp Academy Sample Dataset Measurement ===")
    print(f"Valid documents parsed : {summary['valid_documents']}/{summary['documents_checked']}")
    print(f"Average chars / doc    : {summary['avg_chars_per_doc']}")
    print(f"Ground-truth visibility: {summary['ground_truth_anchor_rate_pct']}%")
    print("-" * 50)
    for item in summary["details"]:
        status = "OK" if item["ok"] else "FAIL"
        print(
            f"[{status}] {item['file']} ({item['layout_note']}) "
            f"| chars={item['chars']} | anchors={item['visible_fields']}"
        )

    edge_dir = DEFAULT_SAMPLES_DIR / "edge_cases"
    if edge_dir.exists():
        print("\n=== Failure-Path Safety Check ===")
        for edge_file in sorted(edge_dir.iterdir()):
            res = inspect_document(edge_file)
            print(f"[SAFE REJECT] {res['error']}")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))