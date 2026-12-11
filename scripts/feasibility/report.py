"""Loading reports, checks the schema can't express, and output file locations."""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePath
from typing import TypeVar

from jsonschema import Draft202012Validator, ValidationError, validators

P = TypeVar("P", bound=PurePath)

_UNESCAPED_DOLLAR = re.compile(r"(?<!\\)\$")


def to_python_pattern(pattern: str) -> str:
    """JSON Schema patterns follow ECMA-262, where `$` matches only at the very end.
    Python's `$` (used by jsonschema) also matches before a trailing newline, so
    "052\\n" would pass "^[0-9]{3}$". Translate unescaped `$` to `\\Z`."""
    return _UNESCAPED_DOLLAR.sub(r"\\Z", pattern)


def _ecma_pattern(validator, pattern, instance, schema):
    if validator.is_type(instance, "string") and not re.search(to_python_pattern(pattern), instance):
        yield ValidationError(f"{instance!r} does not match {pattern!r}")


ReportValidator = validators.extend(Draft202012Validator, {"pattern": _ecma_pattern})

SUMMARY_FILENAME = "summary.csv"


SLUG_MAX = 40
_REPORT_FILE = re.compile(r"^[0-9]{3}\.json$")
_REPORT_FOLDER = re.compile(r"^[0-9]{3}-")


def markdown_path(json_path: P) -> P:
    """reports/052-x/052.json -> reports/052-x/052.md (same folder, any platform's path style)."""
    return json_path.with_suffix(".md")


def slugify(text: str, max_len: int = SLUG_MAX) -> str:
    """Lowercase kebab-case of letters and digits, cut at a word boundary to max_len.

    Lowercase only, so folder names can't clash on case-insensitive file systems
    (macOS, Windows).
    """
    words = re.findall(r"[a-z0-9]+", text.lower())
    out = ""
    for w in words:
        candidate = f"{out}-{w}" if out else w
        if len(candidate) > max_len:
            break
        out = candidate
    return out or (words[0][:max_len] if words else "")


def short_name_slug(report: dict) -> str:
    """The folder slug: from measure.shortName, else the first four words of the title."""
    m = report["measure"]
    if m.get("shortName"):
        slug = slugify(m["shortName"])
    else:
        slug = slugify(" ".join(re.findall(r"[A-Za-z0-9]+", m.get("title", ""))[:4]))
    return slug or "measure"


def report_folder(reports_dir: P, report: dict) -> P:
    """reports/<number>-<short-name>/ for a report."""
    return reports_dir / f"{report['measure']['number']}-{short_name_slug(report)}"


def summary_path(reports_dir: P) -> P:
    return reports_dir / SUMMARY_FILENAME


def report_files(reports_dir: Path) -> list[Path]:
    """Measure reports: reports/<n>-<short-name>/<n>.json, plus any new reports/<n>.json
    not yet filed into a folder. Sorted by measure number, then path."""
    found = [p for p in reports_dir.glob("*.json") if p.is_file() and _REPORT_FILE.match(p.name)]
    for folder in reports_dir.iterdir() if reports_dir.is_dir() else []:
        if folder.is_dir() and _REPORT_FOLDER.match(folder.name):
            found += [p for p in folder.glob("*.json") if p.is_file() and _REPORT_FILE.match(p.name)]
    return sorted(found, key=lambda p: (p.stem, str(p)))


def load_json(path: Path) -> object:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data: object) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def check_consistency(report: dict, file_stem: str | None = None) -> list[str]:
    """Rules that span several fields. Assumes the report already passed schema validation."""
    errors: list[str] = []
    findings = report.get("findings", [])

    number = report["measure"]["number"]
    if file_stem is not None and file_stem != number:
        errors.append(f"file name '{file_stem}' does not match measure number '{number}'")

    ids = [f["id"] for f in findings]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        errors.append(f"duplicate finding id(s): {', '.join(duplicates)}")

    for f in findings:  # ids are <measure>-<criterion>-<index>, e.g. 052-C3-01
        if not f["id"].startswith(f"{number}-{f['criterion']}-"):
            errors.append(
                f"finding {f['id']}: id must start with '{number}-{f['criterion']}-' "
                "(measure number and criterion)"
            )

    if report["status"] == "no-specification":
        if findings:
            errors.append("status is 'no-specification' but findings are present")
    elif report["status"] == "assessed":
        if not report["source"].get("specFile"):
            errors.append("status is 'assessed' but source.specFile is empty")

    known = set(ids)
    for element in report.get("dataElements", []):
        for ref in element.get("findingIds", []):
            if ref not in known:
                errors.append(f"data element '{element['name']}' refers to unknown finding {ref}")

    return errors


def _path(error) -> str:
    out = "$"
    for part in error.absolute_path:
        out += f"[{part}]" if isinstance(part, int) else f".{part}"
    return out


def validate(report: object, schema: dict) -> list[str]:
    """JSON Schema (2020-12) errors as '$<path>: <message>', sorted by path."""
    validator = ReportValidator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    errors = sorted(((_path(e), e.message) for e in validator.iter_errors(report)))
    return [f"{path}: {message}" for path, message in errors]


def check_report(report: object, schema: dict, file_stem: str | None = None) -> list[str]:
    """Schema validation followed by consistency checks. Empty list means valid."""
    errors = validate(report, schema)
    if errors:
        return errors
    assert isinstance(report, dict)
    return check_consistency(report, file_stem)
