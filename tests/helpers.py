"""Shared helpers for the test suite."""

import copy
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

SCHEMA_PATH = REPO_ROOT / "rubric" / "report.schema.json"
SCORING_PATH = REPO_ROOT / "rubric" / "scoring.json"


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def load_scoring_config() -> dict:
    return json.loads(SCORING_PATH.read_text(encoding="utf-8"))


def make_finding(fid="052-C1-01", severity="minor", **overrides) -> dict:
    finding = {
        "id": fid,
        "criterion": fid.split("-")[-2],  # <measure>-<criterion>-<index>
        "severity": severity,
        "finding": f"Finding {fid}",
        "evidence": [{"type": "spec", "ref": "Numerator"}],
        "confidence": "verified",
    }
    finding.update(overrides)
    return finding


def make_report(**overrides) -> dict:
    """A minimal valid, assessed report (no scores). Top-level keys can be overridden."""
    report = {
        "measure": {"number": "052", "title": "Test Measure"},
        "source": {"specFile": "specs/052.pdf", "specYear": 2026, "targetProgramYear": 2027},
        "environment": {
            "usQualityCore": "0.5.0",
            "madie": "2026-12",
            "aiModel": "test-model",
            "runDate": "2026-12-10",
        },
        "status": "assessed",
        "findings": [],
    }
    report = copy.deepcopy(report)
    report.update(copy.deepcopy(overrides))
    return report


def make_no_spec_report(**overrides) -> dict:
    base = make_report(
        status="no-specification",
        source={"specFile": None, "specYear": None, "targetProgramYear": 2027},
    )
    base.update(copy.deepcopy(overrides))
    return base


def make_text_pdf(pages: list[str]) -> bytes:
    """A minimal valid PDF with one line of Helvetica text per page ('' gives a blank page)."""

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    n = len(pages)
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
               2: ("<< /Type /Pages /Count %d /Kids [%s] >>"
                   % (n, " ".join(f"{3 + 2 * i} 0 R" for i in range(n)))).encode(),
               3 + 2 * n: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"}
    for i, text in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 700 Td ({esc(text)}) Tj ET".encode() if text else b""
        objects[3 + 2 * i] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                              f"/Contents {4 + 2 * i} 0 R /Resources << /Font << /F1 {3 + 2 * n} 0 R >> >> >>"
                              ).encode()
        objects[4 + 2 * i] = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream)
    out = b"%PDF-1.4\n"
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += b"%d 0 obj\n%s\nendobj\n" % (num, objects[num])
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for num in sorted(objects):
        out += b"%010d 00000 n \n" % offsets[num]
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return out
