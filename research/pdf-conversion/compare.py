"""Compare PDF-to-text tools against the verified extracts (see results.md, ADR-0009).

Two steps. Each tool's library is imported only by its own extractor, so run each
extractor with the library it needs (``uv run --with``; nothing is added to pyproject.toml):

    uv run --with pypdf python research/pdf-conversion/compare.py extract pypdf pypdf-layout
    uv run --with pdfplumber python research/pdf-conversion/compare.py extract pdfplumber pdfplumber-layout
    uv run --with "pymupdf<2" python research/pdf-conversion/compare.py extract pymupdf pymupdf-sort
    uv run --with pymupdf4llm python research/pdf-conversion/compare.py extract pymupdf4llm
    uv run python research/pdf-conversion/compare.py extract mutool docling docling-notables
    uv run python research/pdf-conversion/compare.py score

``extract`` writes per-page text to .cache/pdf-conversion/text/<tool>/<spec>.json.
``score`` needs only the standard library; it compares every tool found there with
reports/work/<n>-extract.json (the ground truth: transcribed, then verified against the PDF).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SPECS_DIR = REPO_ROOT / "inputs" / "specs"
SPECS_MD_DIR = REPO_ROOT / "inputs" / "specs-md"
WORK_DIR = REPO_ROOT / "reports" / "work"
CACHE_DIR = REPO_ROOT / ".cache" / "pdf-conversion"
TEXT_DIR = CACHE_DIR / "text"

MEASURES = ["052", "277", "279", "398", "503"]

# ---------------------------------------------------------------------------
# Extraction (one function per tool: pdf path -> {page number: text})
# ---------------------------------------------------------------------------


def _pypdf(pdf: Path, mode: str) -> dict[int, str]:
    from pypdf import PdfReader

    reader = PdfReader(str(pdf))
    return {i: p.extract_text(extraction_mode=mode) or "" for i, p in enumerate(reader.pages, 1)}


def _pdfplumber(pdf: Path, layout: bool) -> dict[int, str]:
    import pdfplumber

    with pdfplumber.open(str(pdf)) as doc:
        return {i: p.extract_text(layout=layout) or "" for i, p in enumerate(doc.pages, 1)}


def _pymupdf(pdf: Path, sort: bool) -> dict[int, str]:
    import pymupdf

    with pymupdf.open(str(pdf)) as doc:
        return {i: p.get_text("text", sort=sort) for i, p in enumerate(doc, 1)}


def _pymupdf4llm(pdf: Path) -> dict[int, str]:
    import pymupdf
    import pymupdf4llm

    with pymupdf.open(str(pdf)) as doc:
        chunks = pymupdf4llm.to_markdown(doc, page_chunks=True)
    return {i: c["text"] for i, c in enumerate(chunks, 1)}


def _mutool(pdf: Path) -> dict[int, str]:
    exe = shutil.which("mutool")
    if not exe:
        raise RuntimeError("mutool not found on PATH")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(
            [exe, "draw", "-q", "-F", "txt", "-o", f"{tmp}/p%d.txt", str(pdf)], check=True
        )
        files = sorted(Path(tmp).glob("p*.txt"), key=lambda f: int(f.stem[1:]))
        return {int(f.stem[1:]): f.read_text(encoding="utf-8") for f in files}


def split_page_markers(markdown: str) -> dict[int, str]:
    """Split Docling output written by scripts/convert_specs.py on '<!-- page: N -->'."""
    parts = re.split(r"<!-- page: (\d+) -->", markdown)
    return {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts), 2)}


def _docling_existing(pdf: Path) -> dict[int, str]:
    return split_page_markers((SPECS_MD_DIR / pdf.with_suffix(".md").name).read_text("utf-8"))


def _docling_notables(pdf: Path) -> dict[int, str]:
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions(do_table_structure=False)
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )
    doc = converter.convert(str(pdf)).document
    return {n: doc.export_to_markdown(page_no=n).strip() for n in sorted(doc.pages)}


EXTRACTORS = {
    "pypdf": lambda p: _pypdf(p, "plain"),
    "pypdf-layout": lambda p: _pypdf(p, "layout"),
    "pdfplumber": lambda p: _pdfplumber(p, False),
    "pdfplumber-layout": lambda p: _pdfplumber(p, True),
    "pymupdf": lambda p: _pymupdf(p, False),
    "pymupdf-sort": lambda p: _pymupdf(p, True),
    "pymupdf4llm": _pymupdf4llm,
    "mutool": _mutool,
    "docling": _docling_existing,  # existing output; runtime not re-measured
    "docling-notables": _docling_notables,
}


SLOW_TOOLS = {"docling", "docling-notables"}  # docling: existing output / minutes per spec


def run_extract(tools: list[str]) -> None:
    pdfs = sorted(SPECS_DIR.glob("*.pdf"))
    for tool in tools:
        if tool not in SLOW_TOOLS:  # untimed warm-up: imports, model/JIT loading, disk cache
            EXTRACTORS[tool](min(pdfs, key=lambda f: f.stat().st_size))
        for pdf in pdfs:
            start = time.perf_counter()
            pages = EXTRACTORS[tool](pdf)
            seconds = time.perf_counter() - start
            out = TEXT_DIR / tool / f"{pdf.stem}.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            payload = {"seconds": round(seconds, 3), "pages": {str(k): v for k, v in pages.items()}}
            out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            print(f"{tool:18s} {pdf.name}: {len(pages)} pages, {seconds:.2f}s")


# ---------------------------------------------------------------------------
# Scoring (standard library only)
# ---------------------------------------------------------------------------

# usedIn suffixes whose label can be checked, and the label they should sit under.
LABELLED_USES = {
    "performance-met": "performance-met",
    "performance-not-met": "performance-not-met",
    "denominator-exception": "denominator-exception",
    "denominator-exclusion": "denominator-exclusion",
    "numerator-exclusion": "numerator-exclusion",
}

# Label phrases (case-insensitive). Minor variants are tolerated: "Exclusions", "Exception(s)",
# a trailing "(component 1)", space before the colon. Order matters: "not met" before "met".
LABEL_PHRASES = {
    "performance-not-met": r"performance\s+not\s+met",
    "performance-met": r"performance\s+met",
    "denominator-exception": r"denominator\s+exception",
    "denominator-exclusion": r"denominator\s+exclusions?",
    "numerator-exclusion": r"numerator\s+exclusions?",
}
_LABEL_TAIL = r"(?:\s*\((?:s|component\s*\d+|criteria\s*\d+)\))?\s*(?::|\||$)"
_HEADING_PREFIX = re.compile(r"[\s|#*>\-]*(?:OR\s+)?$", re.I)
LABEL_PATTERNS = {
    k: re.compile(r"(?<![A-Za-z])" + v + r"(?:s\b)?" + _LABEL_TAIL, re.I | re.M)
    for k, v in LABEL_PHRASES.items()
}

# Section headings that end the scope of the previous population label. Without these, a code
# quoted in a note under "DENOMINATOR (CRITERIA 2)" would inherit "Performance Not Met" carried
# over from the previous page. They are matched at the start of a line or table cell only.
RESET_PATTERN = re.compile(
    r"[\s#*>\-]*((?:denominator(?!\s+(?:exclusions?|exception))|numerator(?!\s+(?:exclusions?|options))"
    r"|submission\s+criteria|component\s+\d|rationale|clinical\s+recommendation|definition)\b)",
    re.I,
)

CODE_RE = re.compile(r"(?<![A-Za-z0-9.])([A-Z]\d{2,4}[A-Z0-9]?(?:\.[A-Z0-9]{1,4})?|\d{5}[A-Z]?)(?![A-Za-z0-9])")


def clean(text: str) -> str:
    """Strip Markdown emphasis and underline tags so labels and codes match in any format."""
    return re.sub(r"</?u>|\*\*|_", "", text)


def find_labels(text: str) -> list[tuple[int, str | None]]:
    """Return (character offset, label type) for every population label in ``text``.

    A label is a label phrase followed by a colon (anywhere in a line, so it also works for
    tools that merge lines), or a label phrase alone at the start of a line or table cell.
    A sentence such as "Denominator Exception(s) are determined ..." is not a label.
    Section headings (RESET_PATTERN) are returned with label None: they end the scope of the
    label before them.
    """
    found: list[tuple[int, str | None]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        for label, pat in LABEL_PATTERNS.items():
            for m in pat.finditer(body):
                # Without a colon the phrase is only a label if it is a heading, i.e. it starts
                # the line or table cell ("Performance Not Met (c2 equals 5 patients)" is prose).
                if ":" in m.group(0) or _HEADING_PREFIX.match(body[: m.start()].rsplit("|", 1)[-1]):
                    found.append((offset + m.start(), label))
        for cell in [0] + [m.end() for m in re.finditer(r"\|", body)]:
            m = RESET_PATTERN.match(body, cell)
            if m:
                found.append((offset + m.start(1), None))
        offset += len(line)
    return sorted(set(found), key=lambda x: x[0])


def find_code(text: str, code: str) -> list[int]:
    """Offsets of ``code`` as a whole token (not inside a longer alphanumeric/dotted token)."""
    pat = re.compile(r"(?<![A-Za-z0-9.])" + re.escape(code) + r"(?![A-Za-z0-9]|\.[A-Za-z0-9])")
    return [m.start() for m in pat.finditer(text)]


def nearest_preceding_label(text: str, offset: int) -> str | None:
    """The label type of the closest label that starts before ``offset`` (None if none)."""
    best: str | None = None
    for pos, label in find_labels(text):
        if pos <= offset:
            best = label
        else:
            break
    return best


def occurrence_labels(text: str, code: str) -> list[str | None]:
    """The nearest preceding label (or None) for every whole-token occurrence of ``code``."""
    return [nearest_preceding_label(text, o) for o in find_code(text, code)]


def code_recall(pages: dict[int, str], codes: list[dict]) -> tuple[int, int, list[str]]:
    """(found, total, missing) over ground-truth codes: each must appear on a cited page."""
    found, missing = 0, []
    for c in codes:
        if any(find_code(pages.get(p, ""), c["code"]) for p in c["pages"]):
            found += 1
        else:
            missing.append(f"{c['code']}@{c['pages']}")
    return found, len(codes), missing


def use_label(used_in: str) -> tuple[str, str | None]:
    """'1:denominator-exception' -> ('1', 'denominator-exception') if labelled, else (id, None)."""
    crit, _, use = used_in.partition(":")
    return crit, LABELLED_USES.get(use.strip())


def label_checks(codes: list[dict]) -> list[tuple[str, str, list[int]]]:
    """Ground-truth (code, expected label, cited pages), one row per labelled (code, usedIn)."""
    rows, seen = [], set()
    for c in codes:
        for u in c["usedIn"]:
            expected = use_label(u)[1]
            if expected and (c["code"], u) not in seen:
                seen.add((c["code"], u))
                rows.append((c["code"], expected, c["pages"]))
    return rows


def score_labels(pages: dict[int, str], codes: list[dict]) -> tuple[int, int, list[str]]:
    """Label association: (correct, total, failures) over labelled ground-truth code uses.

    A use is correct when, over the occurrences of the code on its cited pages, (a) at least one
    has the expected label as its nearest preceding label, and (b) none has a different
    population label. Occurrences with no label before them are neutral (e.g. a code quoted in
    a narrative or a flow-diagram caption). Condition (b) matters: a code that appears once
    under the right label and once under the wrong one is a failure, not a pass.
    """
    correct, total, fails = 0, 0, []
    for code, expected, cited in label_checks(codes):
        total += 1
        labels = [l for p in cited for l in occurrence_labels(pages.get(p, ""), code)]
        wrong = sorted({l for l in labels if l not in (None, expected)})
        if expected in labels and not wrong:
            correct += 1
        elif not labels:
            fails.append(f"{code} expected {expected}, code not found (p{cited})")
        else:
            got = wrong or ["no label before it"]
            fails.append(f"{code} expected {expected}, got {', '.join(got)} (p{cited})")
    return correct, total, fails


# ---------------------------------------------------------------------------
# Prototype: template-specific parser over plain text
# ---------------------------------------------------------------------------
# The CMS MIPS CQM template prints each population as a label ("Performance Met:",
# "Denominator Exception:", ...) followed by its text and codes, and the plain-text tools keep
# that order. So a deterministic rule works: a block starts at a label and ends at the next
# label or the next section heading; every code token in the block belongs to its label.
# The parser also reports blocks that break the template's invariant, which is how it
# catches broken input instead of trusting it (see review_flags).

SINGLE_CODE_LABELS = {"performance-met", "performance-not-met", "denominator-exception"}


def parse_blocks(text: str) -> list[dict]:
    """Split one page of text into label blocks: [{'label', 'offset', 'codes': [...]}]."""
    marks = find_labels(text)
    blocks = []
    for i, (pos, label) in enumerate(marks):
        if label is None:
            continue
        end = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        # Skip the label phrase itself so "Performance Met" is not read as part of a code.
        codes = [m.group(1) for m in CODE_RE.finditer(text, pos, end)]
        blocks.append({"label": label, "offset": pos, "codes": codes})
    return blocks


def review_flags(pages: dict[int, str]) -> list[str]:
    """Blocks that break the template (flag for a person or a PDF check).

    In the 5 pilot specs every Performance Met / Performance Not Met / Denominator Exception
    block holds exactly one quality-data code, so a block with none (label detached from its
    code) or several (a neighbour's code pulled in) is a likely conversion error.
    """
    flags = []
    for page, text in sorted(pages.items()):
        for b in parse_blocks(text):
            if b["label"] in SINGLE_CODE_LABELS and len(b["codes"]) != 1:
                flags.append(f"p{page} {b['label']}: {len(b['codes'])} codes {b['codes']}")
    return flags


def truth_label_pairs(codes: list[dict]) -> set[tuple[str, str]]:
    """Ground-truth (code, label type) pairs; 'denominator-exclusion (reference coding...)' counts."""
    pairs = set()
    for c in codes:
        for u in c["usedIn"]:
            use = u.partition(":")[2].strip()
            for label in LABEL_PHRASES:
                if use == label or use.startswith(label + " "):
                    pairs.add((c["code"], label))
    return pairs


def score_parser(pages: dict[int, str], codes: list[dict]) -> dict:
    """Precision/recall of the (code, label) pairs the parser emits against the ground truth."""
    truth = truth_label_pairs(codes)
    pred = {(code, b["label"]) for t in pages.values() for b in parse_blocks(t) for code in b["codes"]}
    hit = truth & pred
    return {
        "truth": len(truth), "pred": len(pred), "hit": len(hit),
        "missed": sorted(truth - pred), "extra": sorted(pred - truth),
        "flags": review_flags(pages),
    }


def text_layer_pages(pages: dict[int, str], minimum: int = 200) -> set[int]:
    """Pages with a text layer (flow-diagram pages are images and come out nearly empty)."""
    return {p for p, t in pages.items() if len(t.strip()) >= minimum}


def pair_recall(pages: dict[int, str], codes: list[dict], text_pages: set[int]) -> tuple[int, int]:
    """Stricter recall: every (code, cited page) pair on a text-layer page must be found."""
    found = total = 0
    for c in codes:
        for p in c["pages"]:
            if p in text_pages:
                total += 1
                found += bool(find_code(pages.get(p, ""), c["code"]))
    return found, total


def criteria_pages(extract: dict) -> set[int]:
    pages: set[int] = set()
    for sc in extract["submissionCriteria"]:
        for pop in sc["populations"]:
            pages.update(pop["pages"])
    for c in extract["codes"]:
        pages.update(c["pages"])
    return pages


def spurious_codes(pages: dict[int, str], extract: dict) -> list[str]:
    """Code-like tokens on criteria pages that are not ground-truth codes (any page)."""
    truth = {c["code"] for c in extract["codes"]}
    out: set[str] = set()
    for p in criteria_pages(extract):
        for m in CODE_RE.finditer(pages.get(p, "")):
            tok = m.group(1)
            if tok not in truth:
                out.add(f"{tok}@{p}")
    return sorted(out)


def _norm(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u00ad", "")
    text = re.sub(r"(?<=\w)-\s+(?=[a-z])", "-", text)  # tolerate "co- morbid" style wraps
    return re.sub(r"\s+", " ", text)


def reading_order(text: str, sentences: list[str]) -> tuple[int, bool]:
    """(sentences found intact, whether the found ones appear in the given order).

    A sentence counts as found only if it appears whole, i.e. not interleaved with other text.
    """
    norm = _norm(text)
    positions = [norm.find(_norm(s)) for s in sentences]
    present = [p for p in positions if p >= 0]
    return len(present), present == sorted(present)


# Reading order check (503, PDF p.9): consecutive sentences verified in the PDF text
# (see results.md for how they were chosen). Filled from READING_ORDER_PATH if present.
READING_ORDER_PATH = Path(__file__).with_name("reading_order_503_p9.json")


def load_tool(tool: str, measure: str) -> tuple[dict[int, str], float] | None:
    path = TEXT_DIR / tool / f"2026_Measure_{measure}_MIPSCQM.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text("utf-8"))
    return {int(k): v for k, v in data["pages"].items()}, data["seconds"]


def load_clean(tool: str, measure: str) -> tuple[dict[int, str], float] | None:
    loaded = load_tool(tool, measure)
    if loaded is None:
        return None
    return {p: clean(t) for p, t in loaded[0].items()}, loaded[1]


def with_population_uses(extract: dict) -> dict:
    """Copy of ``extract`` whose codes also carry the label of the population that lists them.

    Some extracts (503) give a code a coarse usedIn ("1:numerator") but list it under a
    Performance Met / Not Met / Denominator Exception population via codeIds. Both are ground
    truth, so merge them into usedIn.
    """
    out = json.loads(json.dumps(extract))
    by_id = {c["id"]: c for c in out["codes"]}
    for sc in out["submissionCriteria"]:
        for pop in sc["populations"]:
            if pop["type"] not in LABELLED_USES:
                continue
            for cid in pop.get("codeIds", []):
                use = f"{sc['id']}:{pop['type']}"
                if cid in by_id and use not in by_id[cid]["usedIn"]:
                    by_id[cid]["usedIn"].append(use)
    return out


def load_truth(measure: str) -> dict:
    return with_population_uses(json.loads((WORK_DIR / f"{measure}-extract.json").read_text("utf-8")))


def available_tools() -> list[str]:
    if not TEXT_DIR.exists():
        return []
    return sorted(p.name for p in TEXT_DIR.iterdir() if p.is_dir())


def run_score(tools: list[str], verbose: bool) -> dict:
    summary: dict = {}
    order = json.loads(READING_ORDER_PATH.read_text("utf-8")) if READING_ORDER_PATH.exists() else None
    for tool in tools:
        row = {"per_spec": {}}
        tot = {"pf": 0, "pt2": 0, "rf": 0, "rt": 0, "lc": 0, "lt": 0, "chars": 0, "sec": 0.0, "spur": 0}
        for m in MEASURES:
            loaded = load_tool(tool, m)
            if loaded is None:
                continue
            raw_pages, secs = loaded
            pages = {n: clean(t) for n, t in raw_pages.items()}
            truth = load_truth(m)
            rf, rt, missing = code_recall(pages, truth["codes"])
            lc, lt, lfails = score_labels(pages, truth["codes"])
            spur = spurious_codes(pages, truth)
            ref = load_tool("mutool", m)
            pf, pt = pair_recall(pages, truth["codes"], text_layer_pages(ref[0]) if ref else set(pages))
            chars = sum(len(re.sub(r"\s+", " ", t)) for t in raw_pages.values())  # whitespace collapsed
            row["per_spec"][m] = {
                "recall": [rf, rt], "pair_recall": [pf, pt], "label": [lc, lt], "spurious": len(spur), "chars": chars,
                "seconds": secs, "missing": missing, "label_fails": lfails, "spurious_list": spur,
            }
            parsed = score_parser(pages, truth["codes"])
            row["per_spec"][m]["parser"] = parsed
            tot["flags"] = tot.get("flags", 0) + len(parsed["flags"])
            for k, v in (("pt", parsed["truth"]), ("pp", parsed["pred"]), ("ph", parsed["hit"])):
                tot[k] = tot.get(k, 0) + v
            for k, v in (("pf", pf), ("pt2", pt), ("rf", rf), ("rt", rt), ("lc", lc), ("lt", lt), ("chars", chars),
                         ("sec", secs), ("spur", len(spur))):
                tot[k] += v
        if order and (loaded := load_clean(tool, "503")):
            row["reading_order_503_p9"] = reading_order(loaded[0].get(9, ""), order["sentences"])
            row["reading_order_503_p9_total"] = len(order["sentences"])
        row["total"] = tot
        summary[tool] = row
    return summary


def format_report(summary: dict) -> str:
    lines = ["## Totals", "",
             "| Tool | Code recall (any cited page) | Code-page pairs (text pages) | Label accuracy | Spurious tokens | Chars, whitespace collapsed (all specs) | Seconds |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for tool, row in summary.items():
        t = row["total"]
        if not t["rt"]:
            continue
        lines.append(
            f"| {tool} | {t['rf']}/{t['rt']} ({t['rf']/t['rt']:.1%}) | "
            f"{t['pf']}/{t['pt2']} ({t['pf']/max(t['pt2'],1):.1%}) | "
            f"{t['lc']}/{t['lt']} ({t['lc']/max(t['lt'],1):.1%}) | {t['spur']} | "
            f"{t['chars']:,} | {t['sec']:.1f} |")
    lines += ["", "## Label accuracy per spec (correct/total)", "",
              "| Tool | " + " | ".join(MEASURES) + " |", "| --- |" + " --- |" * len(MEASURES)]
    for tool, row in summary.items():
        cells = []
        for m in MEASURES:
            s = row["per_spec"].get(m)
            cells.append(f"{s['label'][0]}/{s['label'][1]}" if s else "-")
        lines.append(f"| {tool} | " + " | ".join(cells) + " |")
    lines += ["", "## Characters (whitespace collapsed) / seconds per spec", "",
              "| Tool | " + " | ".join(MEASURES) + " |", "| --- |" + " --- |" * len(MEASURES)]
    for tool, row in summary.items():
        cells = []
        for m in MEASURES:
            sp = row["per_spec"].get(m)
            cells.append(f"{sp['chars']:,} / {sp['seconds']:.2f}s" if sp else "-")
        lines.append(f"| {tool} | " + " | ".join(cells) + " |")
    lines += ["", "## Template parser over each tool's text (precision/recall of code-label pairs; "
              "flags = blocks breaking the one-code invariant)", "",
              "| Tool | Pairs correct | Predicted | Truth | Precision | Recall | Review flags |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for tool, row in summary.items():
        t = row["total"]
        if t.get("pt"):
            lines.append(f"| {tool} | {t['ph']} | {t['pp']} | {t['pt']} | {t['ph']/max(t['pp'],1):.1%} | "
                         f"{t['ph']/t['pt']:.1%} | {t['flags']} |")
    lines += ["", "## Label failures", ""]
    for tool, row in summary.items():
        for m, s in row["per_spec"].items():
            for f in dict.fromkeys(s["label_fails"]):  # de-duplicate, keep order
                lines.append(f"- {tool} {m}: {f}")
    lines += ["", "## Missing codes", ""]
    for tool, row in summary.items():
        for m, s in row["per_spec"].items():
            if s["missing"]:
                lines.append(f"- {tool} {m}: {', '.join(s['missing'])}")
    lines += ["", "## Reading order 503 p.9", ""]
    for tool, row in summary.items():
        if "reading_order_503_p9" in row:
            n, ok = row["reading_order_503_p9"]
            lines.append(f"- {tool}: {n}/{row['reading_order_503_p9_total']} sentences intact, "
                         f"{'in order' if ok else 'out of order'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="write per-page text for the named tools")
    e.add_argument("tools", nargs="+", choices=sorted(EXTRACTORS))
    s = sub.add_parser("score", help="score every tool found under .cache/pdf-conversion/text")
    s.add_argument("tools", nargs="*")
    s.add_argument("--json", type=Path, help="also write the full summary as JSON")
    args = ap.parse_args(argv)
    if args.cmd == "extract":
        run_extract(args.tools)
        return 0
    summary = run_score(args.tools or available_tools(), verbose=False)
    print(format_report(summary))
    if args.json:
        args.json.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
