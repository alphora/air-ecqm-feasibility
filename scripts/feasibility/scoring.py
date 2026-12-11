"""Score calculation from findings (see docs/adr/0004, 0008 and 0013).

All numbers come from rubric/scoring.json; nothing is hard-coded here.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable

SEVERITIES = ("trivial", "minor", "moderate", "major", "severe")


def load_config(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    missing = [s for s in SEVERITIES if s not in config.get("deductions", {})]
    if missing:
        raise ValueError(f"{path}: deductions missing for {', '.join(missing)}")
    for key in ("maxScore", "severeCap", "bands", "criteria", "classBySeverity", "scoredCriteria", "workloadScale", "flags", "blocking"):
        if key not in config:
            raise ValueError(f"{path}: missing '{key}'")
    missing = [s for s in ("none", *SEVERITIES) if s not in config["classBySeverity"]]
    if missing:
        raise ValueError(f"{path}: classBySeverity missing for {', '.join(missing)}")
    labels = {b["label"] for b in config["bands"]}
    unknown = sorted(set(config["classBySeverity"].values()) - labels)
    if unknown:
        raise ValueError(f"{path}: classBySeverity names unknown bands: {', '.join(unknown)}")
    if config["workloadScale"] <= 0:
        raise ValueError(f"{path}: workloadScale must be positive")
    return config


def score(findings: Iterable[dict], config: dict) -> int:
    """Criterion sub-score: max(0, max − Σ deductions); capped at severeCap if any is severe."""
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


def band_range(label: str, config: dict) -> tuple[int, int]:
    """The (min, max) score of a band: from its own min to just below the next band up."""
    mins = sorted(b["min"] for b in config["bands"])
    low = next(b["min"] for b in config["bands"] if b["label"] == label)
    higher = [m for m in mins if m > low]
    return low, (higher[0] - 1 if higher else config["maxScore"])


def _rank(severity: str) -> int:
    return SEVERITIES.index(severity)


def class_findings(findings: list[dict], config: dict) -> tuple[str, list[str]]:
    """The worst severity among the class criteria (C1–C4), and the ids of those findings."""
    eligible = [f for f in findings if f["criterion"] in config["scoredCriteria"]]
    if not eligible:
        return "none", []
    worst = max((f["severity"] for f in eligible), key=_rank)
    return worst, sorted(f["id"] for f in eligible if f["severity"] == worst)


def workload(findings: Iterable[dict], config: dict) -> int:
    """Sum of severity points over the scored (C1–C4) findings (ADR-0013)."""
    return sum(config["deductions"][f["severity"]] for f in findings if f["criterion"] in config["scoredCriteria"])


def _matching(findings: Iterable[dict], rule: dict, below: str | None = None) -> list[str]:
    low = _rank(rule["minSeverity"])
    high = _rank(below) if below else len(SEVERITIES)
    return sorted(f["id"] for f in findings if f["criterion"] in rule["criteria"] and low <= _rank(f["severity"]) < high)


def flag_ids(findings: Iterable[dict], config: dict) -> list[str]:
    """Non-technical (C5) findings serious enough to report with the score, but not blocking."""
    return _matching(findings, config["flags"], below=config["blocking"]["minSeverity"])


def blocking_ids(findings: Iterable[dict], config: dict) -> list[str]:
    """Non-technical (C5) findings that stop the conversion going ahead (ADR-0013)."""
    return _matching(findings, config["blocking"])


def overall_score(findings: list[dict], config: dict) -> tuple[int, str]:
    """overall = class max − class width × min(1, workload ÷ workloadScale), rounded half up.

    The class is the band named by the worst C1–C4 severity, and workload counts C1–C4 only
    (ADR-0013). C5 findings never change the score.
    """
    label = config["classBySeverity"][class_findings(findings, config)[0]]
    low, high = band_range(label, config)
    share = min(1.0, workload(findings, config) / config["workloadScale"])
    return math.floor(high - (high - low) * share + 0.5), label


def calculate_scores(findings: list[dict], config: dict) -> dict:
    findings = list(findings)
    overall, label = overall_score(findings, config)
    return {
        "overall": overall,
        "band": label,
        "classSetBy": class_findings(findings, config)[1],
        "workload": workload(findings, config),
        "flags": flag_ids(findings, config),
        "blockedBy": blocking_ids(findings, config),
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
