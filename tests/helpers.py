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


def make_finding(fid="C1-01", severity="minor", **overrides) -> dict:
    finding = {
        "id": fid,
        "criterion": fid.split("-")[0],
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
