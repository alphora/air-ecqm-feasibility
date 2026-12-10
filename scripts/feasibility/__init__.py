"""Feasibility report tooling: validation, scoring and rendering.

Schema validation uses the jsonschema package; the project is managed with uv.
"""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUBRIC_DIR = REPO_ROOT / "rubric"
SCHEMA_PATH = RUBRIC_DIR / "report.schema.json"
SCORING_PATH = RUBRIC_DIR / "scoring.json"
REPORTS_DIR = REPO_ROOT / "reports"
