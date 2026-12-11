"""Validate, score and render every feasibility report in a folder.

Usage:
    python scripts/score.py [REPORTS_DIR]

REPORTS_DIR defaults to the repository's reports/ folder. Each measure's report lives in
its own folder, reports/<number>-<short-name>/<number>.json (the short name comes from
measure.shortName, else the title). A new report written as reports/<number>.json is
moved into its folder. For each report:

1. check it against rubric/report.schema.json and the consistency rules
2. calculate scores from rubric/scoring.json and write them into the JSON
3. move it into its folder if needed, and write <number>.md next to it

Then write summary.csv and summary.md (the roll-up report) for all valid reports.
Exits with status 1 if any report is invalid; invalid reports are left unchanged and
are not included in the summary.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility import REPORTS_DIR, SCHEMA_PATH, SCORING_PATH  # noqa: E402
from feasibility.render import SUMMARY_COLUMNS, render_markdown, render_summary, summary_row  # noqa: E402
from feasibility.report import (  # noqa: E402
    check_report,
    load_json,
    markdown_path,
    report_files,
    report_folder,
    summary_path,
    write_json,
)
from feasibility.scoring import calculate_scores, load_config  # noqa: E402


def file_report(path: Path, target: Path, reports_dir: Path) -> Path:
    """Move a report (and its old .md) to `target`, removing the old folder if it's empty."""
    if path == target:
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    path.replace(target)
    old_md = markdown_path(path)
    if old_md.exists():
        old_md.unlink()
    old_dir = path.parent
    if old_dir != reports_dir and old_dir != target.parent and not any(old_dir.iterdir()):
        old_dir.rmdir()
    return target


def process(
    reports_dir: Path, schema: dict, config: dict
) -> tuple[list[dict], dict[Path, list[str]], list[dict], dict[str, str]]:
    """Score, file and render each report.

    Returns (summary rows, errors by file, scored reports, link to each measure's Markdown
    report relative to reports_dir, keyed by measure number).
    """
    rows: list[dict] = []
    scored: list[dict] = []
    links: dict[str, str] = {}
    failures: dict[Path, list[str]] = {}

    paths = report_files(reports_dir)
    by_number: dict[str, list[Path]] = {}
    for p in paths:
        by_number.setdefault(p.stem, []).append(p)
    for number, dupes in by_number.items():
        if len(dupes) > 1:
            names = ", ".join(str(d.relative_to(reports_dir)) for d in dupes)
            for d in dupes:
                failures[d] = [f"more than one report for measure {number}: {names}; keep one"]

    for path in paths:
        if path in failures:
            continue
        try:
            report = load_json(path)
        except ValueError as e:
            failures[path] = [f"not valid JSON: {e}"]
            continue

        errors = check_report(report, schema, file_stem=path.stem)
        if errors:
            failures[path] = errors
            continue

        if report["status"] == "assessed":
            report["scores"] = calculate_scores(report["findings"], config)
        else:
            report.pop("scores", None)

        target = report_folder(reports_dir, report) / path.name
        if target != path and target.exists():
            failures[path] = [f"cannot move to {target.relative_to(reports_dir)}: a file is already there"]
            continue
        path = file_report(path, target, reports_dir)
        write_json(path, report)
        md = markdown_path(path)
        md.write_text(render_markdown(report, config), encoding="utf-8", newline="\n")
        rows.append(summary_row(report))
        scored.append(report)
        links[report["measure"]["number"]] = md.relative_to(reports_dir).as_posix()

    return rows, failures, scored, links


def write_summary(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: r["measure"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate, score and render feasibility reports.")
    parser.add_argument("reports_dir", nargs="?", type=Path, default=REPORTS_DIR)
    args = parser.parse_args(argv)
    reports_dir: Path = args.reports_dir

    if not reports_dir.is_dir():
        print(f"Reports folder not found: {reports_dir}", file=sys.stderr)
        return 2

    schema = load_json(SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    config = load_config(SCORING_PATH)

    rows, failures, scored, links = process(reports_dir, schema, config)
    write_summary(summary_path(reports_dir), rows)
    summary_md = summary_path(reports_dir).with_suffix(".md")
    summary_md.write_text(render_summary(scored, config, links), encoding="utf-8", newline="\n")

    for path, errors in failures.items():
        print(f"INVALID {path.name}", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
    print(f"Scored {len(rows)} report(s); {len(failures)} invalid. Summary: {summary_path(reports_dir)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
