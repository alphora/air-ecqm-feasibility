"""Check specification extracts (reports/work/<n>-extract.json) against the schema, the
Markdown they were transcribed from, and the project's coding rules.

Usage:
    python scripts/check_extract.py [--fix] EXTRACT.json|DIR [...]

A directory means every *-extract.json in it. Prints ERRORS and WARNINGS per file; exits 1 if
any file has errors. --fix applies only safe deterministic fixes (qualityDataCode: true on
M-codes, G8xxx/G9xxx codes and CPT II codes that lack it; codeSystem is never changed), then re-checks.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path, PurePath
from typing import TypeVar

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility.report import ReportValidator, load_json  # noqa: E402
from feasibility.template_parser import LABEL_TYPES, SpecParse, parse_spec_text  # noqa: E402

P = TypeVar("P", bound=PurePath)

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = REPO_ROOT / "rubric" / "extract.schema.json"
SPECS_MD_DIR = ("inputs", "specs-md")

# Codes that exist only for quality reporting: M-codes, CPT II, and quality G-codes (G8xxx/G9xxx).
QUALITY_CODE = re.compile(r"^(?:M[0-9]{4}|[0-9]{4}F|G[89][0-9]{3})$")
# Other G-codes (G0000-G7999) are usually billable services, not quality-data codes.
BILLING_G_CODE = re.compile(r"^G[0-7][0-9]{3}$")
PAGE_MARKER = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")
_B = r"(?<![\w.\-/])"  # not glued to a longer word, number, DOI, URL or decimal
_E = r"(?![\w\-/]|\.\w)"
TOKEN_PATTERNS = [
    re.compile(_B + p + _E)
    for p in (r"[GM]\d{4}", r"\d{4}F", r"\d{5}", r"[A-TV-Z]\d{2}(?:\.[0-9A-Z]{1,4})?")
]
URL = re.compile(r"https?://\S+|\bdoi:?\s*\S+", re.IGNORECASE)
BOILERPLATE = re.compile(r"copyright|all rights reserved|disclaimer", re.IGNORECASE)


def markdown_path(root: P, markdown_file: str) -> P:
    """Map source.markdownFile to a path under <root>/inputs/specs-md/.

    root                 markdownFile   result
    /home/u/repo         spec.md        /home/u/repo/inputs/specs-md/spec.md
    C:\\Users\\u\\repo     spec.md        C:\\Users\\u\\repo\\inputs\\specs-md\\spec.md
    C:/Users/u/repo      spec.md        C:\\Users\\u\\repo\\inputs\\specs-md\\spec.md  (Windows flavour)
    """
    return root.joinpath(*SPECS_MD_DIR, markdown_file)


def split_pages(text: str) -> dict[int, str]:
    """Markdown text by page number. Text before the first marker is page 0."""
    pages: dict[int, str] = {}
    parts = PAGE_MARKER.split(text)
    pages[0] = parts[0]
    for i in range(1, len(parts), 2):
        pages[int(parts[i])] = pages.get(int(parts[i]), "") + parts[i + 1]
    return pages


def code_tokens(text: str) -> set[str]:
    """Code-like tokens in text, ignoring URLs/DOIs and copyright/disclaimer lines."""
    found: set[str] = set()
    for line in html.unescape(text).splitlines():
        if BOILERPLATE.search(line):
            continue
        line = URL.sub(" ", line)
        for pattern in TOKEN_PATTERNS:
            found.update(pattern.findall(line))
    return found


def _path(error) -> str:
    out = "$"
    for part in error.absolute_path:
        out += f"[{part}]" if isinstance(part, int) else f".{part}"
    return out


def all_pages(extract: dict) -> list[int]:
    """Every page number cited anywhere in the extract."""
    found: list[int] = []

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in ("pages", "pdfPagesChecked") and isinstance(value, list):
                    found.extend(v for v in value if isinstance(v, int))
                elif key == "page" and isinstance(value, int):
                    found.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(extract)
    return found


def _cited_pages(extract: dict) -> list[int]:
    pages: list[int] = []
    for sc in extract.get("submissionCriteria", []):
        for pop in sc.get("populations", []):
            pages.extend(pop.get("pages", []))
    for code in extract.get("codes", []):
        pages.extend(code.get("pages", []))
    return pages


def use_label(used_in: str) -> str | None:
    """Population label in a usedIn entry: '1:denominator-exception' -> 'denominator-exception'.

    Notes after the label ('1:denominator-exclusion (reference coding)') are ignored; coarse
    uses such as '1:numerator' or '1:denominator' give None.
    """
    use = used_in.partition(":")[2].strip().lower()
    for label in LABEL_TYPES:
        if use == label or re.match(re.escape(label) + r"\b(?!-)", use):
            return label
    return None


def extract_labels(extract: dict) -> dict[str, set[str]]:
    """Population labels each code id is used under: its usedIn entries, plus the populations
    (of a labelled type) that list it in codeIds."""
    labels: dict[str, set[str]] = {c["id"]: set() for c in extract["codes"]}
    for code in extract["codes"]:
        labels[code["id"]].update(filter(None, map(use_label, code.get("usedIn", []))))
    for sc in extract["submissionCriteria"]:
        for pop in sc["populations"]:
            if pop["type"] in LABEL_TYPES:
                for cid in pop.get("codeIds", []):
                    if cid in labels:
                        labels[cid].add(pop["type"])
    return labels


def parser_agreement(extract: dict, parse: SpecParse) -> tuple[list[str], list[str]]:
    """Compare each code's population labels with the template parser's assignment.

    For a code with labelled uses, the parser's blocks that hold the code on its cited pages
    give the labels the spec prints it under. A used label the parser never sees the code
    under is a disagreement: an ERROR when none of those pages has a flagged block (the
    parser is trusted there), a WARNING when one does (the text is suspect: check the PDF).
    Codes the parser cannot find (image-only pages, ranges) are skipped.
    """
    errors: list[str] = []
    warnings: list[str] = []
    labels = extract_labels(extract)
    flagged = parse.flagged_blocks()
    flagged_pages = {f.page for f in parse.flags}
    for i, code in enumerate(extract["codes"]):
        expected = labels[code["id"]]
        pages = set(code["pages"])
        holding = [b for b in parse.blocks
                   if any(c.code == code["code"] and c.page in pages for c in b.codes)]
        seen = {b.label for b in holding}
        missing = expected - seen
        if not expected or not seen or not missing:
            continue
        suspect = any(b.index in flagged for b in holding) or bool(pages & flagged_pages)
        text = (f"$.codes[{i}]: {code['id']} {code['code']}: usedIn lists {sorted(missing)} but the "
                f"template parser finds it only under {sorted(seen)} on page(s) {sorted(pages)}")
        if suspect:
            warnings.append(f"{text}; a block there is flagged by the parser, check the PDF")
        else:
            errors.append(f"{text}; extract disagrees with template parser")
    return errors, warnings


def pdf_check_pages(parse: SpecParse) -> set[int]:
    """Pages ADR-0010 requires checking in the PDF: flagged by the parser, or image-only."""
    return {f.page for f in parse.flags} | set(parse.image_only_pages)


def unverified_warnings(codes: list[dict], parse: SpecParse | None) -> list[str]:
    """Warn about codes without pdfVerified, but only where a PDF check is required.

    Under ADR-0010 only parser-flagged blocks and image-only pages must be checked in the
    PDF, so an unverified code elsewhere is expected. Without the spec text (no parse) we
    can't tell which pages need checking, so every unverified code is reported.
    """
    must_check = pdf_check_pages(parse) if parse is not None else None
    warnings = []
    for i, code in enumerate(codes):
        if code.get("pdfVerified") is True:
            continue
        if must_check is None:
            warnings.append(f"$.codes[{i}]: {code['id']} {code['code']} is not pdfVerified")
        elif must_check & set(code.get("pages", [])):
            pages = sorted(must_check & set(code["pages"]))
            warnings.append(f"$.codes[{i}]: {code['id']} {code['code']} is not pdfVerified, and page(s) "
                            f"{pages} need a PDF check (flagged by the parser or image-only)")
    return warnings


def schema_errors(extract: object, schema: dict) -> list[str]:
    validator = ReportValidator(schema)
    return [f"{_path(e)}: {e.message}" for e in sorted(validator.iter_errors(extract), key=_path)]


def check_extract(extract: object, schema: dict, file_stem: str | None = None,
                  root: Path = REPO_ROOT) -> tuple[list[str], list[str]]:
    """Returns (errors, warnings)."""
    errors = schema_errors(extract, schema)
    if errors:
        return errors, []
    assert isinstance(extract, dict)
    warnings: list[str] = []

    number = extract["measure"]["number"]
    if file_stem is not None and file_stem != f"{number}-extract":
        errors.append(f"$.measure.number: {number!r} does not match file name '{file_stem}' "
                      f"(expected '{number}-extract')")

    codes = extract["codes"]
    ids: set[str] = set()
    for i, code in enumerate(codes):
        if code["id"] in ids:
            errors.append(f"$.codes[{i}].id: duplicate code id {code['id']}")
        ids.add(code["id"])

    def check_refs(where: str, code_ids: list[str]) -> None:
        for cid in code_ids:
            if cid not in ids:
                errors.append(f"{where}: unknown code id {cid}")

    for si, sc in enumerate(extract["submissionCriteria"]):
        for pi, pop in enumerate(sc["populations"]):
            check_refs(f"$.submissionCriteria[{si}].populations[{pi}].codeIds", pop.get("codeIds", []))
    for di, de in enumerate(extract.get("dataElements", [])):
        check_refs(f"$.dataElements[{di}].codeIds", de.get("codeIds", []))

    for i, code in enumerate(codes):
        if QUALITY_CODE.match(code["code"]) and code.get("qualityDataCode") is not True:
            errors.append(f"$.codes[{i}].qualityDataCode: {code['id']} {code['code']} is an M-code, CPT II "
                          "code or G8000-G9999 code and must be true")

    for i, code in enumerate(codes):
        if BILLING_G_CODE.match(code["code"]) and code.get("qualityDataCode") is True:
            warnings.append(f"$.codes[{i}]: {code['id']} {code['code']}: G-code outside G8000-G9999 flagged "
                            "as quality-data code; confirm it reports a measure result rather than a "
                            "billable service")

    source = extract["source"]
    if "pdf" in source["readFrom"] and not source.get("pdfPagesChecked"):
        errors.append("$.source.pdfPagesChecked: required (non-empty) when readFrom includes 'pdf'")

    md_name = source.get("markdownFile")
    pages: dict[int, str] | None = None
    md_text: str | None = None
    if not md_name:
        warnings.append("no source.markdownFile; Markdown-based checks skipped")
    else:
        md = markdown_path(root, md_name)
        if not md.is_file():
            warnings.append(f"Markdown file not found ({md}); Markdown-based checks skipped")
        else:
            md_text = md.read_text(encoding="utf-8")
            pages = split_pages(md_text)

    parse = parse_spec_text(md_text) if md_text is not None else None
    if parse is not None:
        agree_errors, agree_warnings = parser_agreement(extract, parse)
        errors.extend(agree_errors)
        warnings.extend(agree_warnings)

    warnings.extend(unverified_warnings(codes, parse))

    if pages is not None:
        last = max(pages)
        for page in sorted(set(all_pages(extract))):
            if page > last:
                errors.append(f"page {page} is beyond the Markdown's last page marker ({last})")
        cited = [p for p in _cited_pages(extract) if p in pages]
        if cited:
            known = set()
            for code in codes:
                for pattern in TOKEN_PATTERNS:
                    known.update(pattern.findall(code["code"]))
                known.add(code["code"])
            for page in range(min(cited), max(cited) + 1):
                for token in sorted(code_tokens(pages.get(page, "")) - known):
                    warnings.append(f"page {page}: code-like token {token!r} in the Markdown is not in the extract")

    for d in extract.get("discrepancies", []):
        text = f"discrepancy (page {d['page']}): Markdown: {d['markdown']} | PDF: {d['pdf']}"
        if d.get("resolution"):
            text += f" | resolution: {d['resolution']}"
        warnings.append(text)
    return errors, warnings


def apply_fixes(extract: dict) -> list[str]:
    """Set qualityDataCode on quality-data codes lacking it. Returns descriptions of changes."""
    changes: list[str] = []
    for code in extract.get("codes", []):
        if not isinstance(code, dict) or not isinstance(code.get("code"), str):
            continue
        if QUALITY_CODE.match(code["code"]) and code.get("qualityDataCode") is not True:
            code["qualityDataCode"] = True
            changes.append(f"{code.get('id')} {code['code']}: qualityDataCode set to true")
    return changes


def extract_files(inputs: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in inputs:
        files.extend(sorted(p.glob("*-extract.json")) if p.is_dir() else [p])
    return files


def check_file(path: Path, schema: dict, root: Path, fix: bool) -> int:
    """Check one file and print results. Returns the number of errors."""
    print(path)
    try:
        extract = load_json(path)
    except (OSError, ValueError) as e:
        print(f"  ERROR: cannot read JSON: {e}")
        return 1
    stem = path.stem
    errors, warnings = check_extract(extract, schema, stem, root)
    if fix and not schema_errors(extract, schema):
        changes = apply_fixes(extract)
        if changes:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(extract, f, indent=2, ensure_ascii=False)
                f.write("\n")
            for c in changes:
                print(f"  FIXED: {c}")
            errors, warnings = check_extract(extract, schema, stem, root)
    for e in errors:
        print(f"  ERROR: {e}")
    for w in warnings:
        print(f"  WARNING: {w}")
    if not errors and not warnings:
        print("  ok")
    return len(errors)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check specification extracts.")
    parser.add_argument("paths", nargs="+", type=Path, help="extract JSON files or folders")
    parser.add_argument("--fix", action="store_true", help="apply safe deterministic fixes")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    schema = load_json(SCHEMA_PATH)
    files = extract_files(args.paths)
    if not files:
        print("no extract files found", file=sys.stderr)
        return 1
    total = sum(check_file(f, schema, args.root, args.fix) for f in files)
    print(f"\n{len(files)} file(s), {total} error(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
