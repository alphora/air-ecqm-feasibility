"""Score calculation from findings (see docs/adr/0004 and docs/adr/0008).

All numbers come from rubric/scoring.json; nothing is hard-coded here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

SEVERITIES = ("trivial", "minor", "moderate", "major", "severe")


def load_config(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    missing = [s for s in SEVERITIES if s not in config.get("deductions", {})]
    if missing:
        raise ValueError(f"{path}: deductions missing for {', '.join(missing)}")
    for key in ("maxScore", "severeCap", "bands", "criteria"):
        if key not in config:
            raise ValueError(f"{path}: missing '{key}'")
    return config


def score(findings: Iterable[dict], config: dict) -> int:
    """overall = max(0, max − Σ deductions); capped at severeCap if any finding is severe."""
    findings = list(findings)
    total = sum(config["deductions"][f["severity"]] for f in findings)
    result = max(0, config["maxScore"] - total)
    if any(f["severity"] == "severe" for f in findings):
        result = min(result, config["severeCap"])
    return result


def band(value: int, config: dict) -> str:
    for entry in sorted(config["bands"], key=lambda b: b["min"], reverse=True):
        if value >= entry["min"]:
            return entry["label"]
    raise ValueError(f"no band covers score {value}")


def calculate_scores(findings: list[dict], config: dict) -> dict:
    overall = score(findings, config)
    return {
        "overall": overall,
        "band": band(overall, config),
        "byCriterion": {
            criterion: score((f for f in findings if f["criterion"] == criterion), config)
            for criterion in config["criteria"]
        },
    }


def severity_counts(findings: Iterable[dict]) -> dict[str, int]:
    counts = {s: 0 for s in SEVERITIES}
    for f in findings:
        counts[f["severity"]] += 1
    return counts
