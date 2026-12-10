"""Deterministic parser for the CMS MIPS CQM specification template (see docs/adr/0010).

The template prints each population as a label ("Performance Met:", "Denominator
Exception:", ...) followed by its text and code. Read as plain text (pypdf), that order is
kept, so a rule is enough: a block starts at a label and ends at the next label or the next
section heading, and every code token in the block belongs to its label. No AI is involved.

The parser also reports blocks that break the template's invariants. These are the signs of
input that was read wrongly, and the cue for a person (or the sub-agent) to check the PDF:

``block-code-count``
    A Performance Met, Performance Not Met or Denominator Exception block with no code (the
    label is detached from its code) or several (a neighbour's code was pulled in).
``empty-label``
    A label with no text after it (the text was detached from its label).
``unplaced-code``
    A quality-data code (M-code, G8xxx/G9xxx, CPT II) in a numerator or component section
    that sits under no label. Codes in denominator sections legitimately sit under no label.

The rules were tuned on five specs (052, 277, 279, 398, 503). Run the parser over every spec
and review the flags before relying on it for the rest.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import asdict, dataclass, field

from .spec_text import image_only_pages, split_pages

# Label phrases (case-insensitive). Minor variants are tolerated: "Exclusions", "Exception(s)",
# a trailing "(component 1)", a space before the colon. "not met" is tried before "met".
LABEL_PHRASES = {
    "performance-not-met": r"performance\s+not\s+met",
    "performance-met": r"performance\s+met",
    "denominator-exception": r"denominator\s+exception",
    "denominator-exclusion": r"denominator\s+exclusions?",
    "numerator-exclusion": r"numerator\s+exclusions?",
}
LABEL_TYPES = tuple(LABEL_PHRASES)

# In the pilot specs each of these holds exactly one quality-data code.
SINGLE_CODE_LABELS = frozenset({"performance-met", "performance-not-met", "denominator-exception"})

_LABEL_TAIL = r"(?:\s*\((?:s|component\s*\d+|criteria\s*\d+)\))?\s*(?::|\||$)"
_LABEL_PATTERNS = {
    k: re.compile(r"(?<![A-Za-z])" + v + r"(?:s\b)?" + _LABEL_TAIL, re.I | re.M)
    for k, v in LABEL_PHRASES.items()
}
# What may precede a label that has no colon: only connectors and table/Markdown decoration.
_HEADING_PREFIX = re.compile(r"[\s|#*>\-]*(?:OR\s+)?$", re.I)

# Section headings. They end the scope of the previous label, so a code quoted in a note under
# "DENOMINATOR (CRITERIA 2)" is not read as belonging to "Performance Not Met" from the page
# before. Matched at the start of a line (or table cell) only.
_SECTION_RE = re.compile(
    r"[\s#*>\-]*((?:denominator(?!\s+(?:exclusions?|exception))|numerator(?!\s+(?:exclusions?|options))"
    r"|submission\s+criteria|component\s+\d|rationale|clinical\s+recommendation|definition)\b)",
    re.I,
)
_CRITERIA_ID_RE = re.compile(r"criteria\s*(\d+)", re.I)

# A code token: HCPCS/ICD-10-style letter plus digits (M1215, G9432, J44.9), CPT (99213) or
# CPT Category II (4000F). Not glued to a longer word, number or decimal.
CODE_RE = re.compile(
    r"(?<![A-Za-z0-9.])([A-Z]\d{2,4}[A-Z0-9]?(?:\.[A-Z0-9]{1,4})?|\d{5}[A-Z]?|\d{4}F)(?![A-Za-z0-9])"
)
# Codes that exist only for quality reporting: M-codes, CPT II and G8xxx/G9xxx.
QUALITY_CODE_RE = re.compile(r"^(?:M\d{4}|\d{4}F|G[89]\d{3})$")

# Running footer lines and connectors, ignored when deciding whether a label has text.
_NOISE_LINE = re.compile(
    r"^\s*(?:OR|AND|Page\s+\d+\s+of\s+\d+|Version\s+[\d.]+|CPT only copyright.*"
    r"|(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{4})\s*$",
    re.I,
)


@dataclass(frozen=True)
class CodeRef:
    code: str
    page: int


@dataclass
class Block:
    """One population label and what follows it, up to the next label or section heading."""

    index: int
    label: str  # population type, e.g. "performance-met"
    label_text: str  # as printed, e.g. "Performance Met"
    page: int  # page where the label is printed
    criteria: str | None  # submission criteria id ("1", "2"), None if the spec has no headings
    section: str | None  # nearest section heading: "numerator", "component", ...
    text: str  # text after the label (footers and OR/AND connectors removed)
    codes: list[CodeRef] = field(default_factory=list)  # distinct codes, in order

    @property
    def code_values(self) -> list[str]:
        return [c.code for c in self.codes]

    @property
    def pages(self) -> list[int]:
        """Pages the block covers: its label's page and the pages of its codes."""
        return sorted({self.page, *(c.page for c in self.codes)})


@dataclass(frozen=True)
class Flag:
    kind: str  # block-code-count | empty-label | unplaced-code
    page: int
    message: str
    block: int | None = None  # Block.index, None for unplaced-code


@dataclass
class SpecParse:
    page_count: int
    image_only_pages: list[int]
    blocks: list[Block]
    flags: list[Flag]
    unplaced: list[CodeRef]  # codes (any kind) under no label, for information

    def flagged_blocks(self) -> set[int]:
        return {f.block for f in self.flags if f.block is not None}

    def to_dict(self) -> dict:
        return {
            "pageCount": self.page_count,
            "imageOnlyPages": self.image_only_pages,
            "blocks": [
                {
                    "index": b.index, "label": b.label, "labelText": b.label_text, "page": b.page,
                    "criteria": b.criteria, "section": b.section, "text": b.text,
                    "codes": [asdict(c) for c in b.codes],
                    "flagged": b.index in self.flagged_blocks(),
                }
                for b in self.blocks
            ],
            "flags": [asdict(f) for f in self.flags],
            "unplacedCodes": [asdict(c) for c in self.unplaced],
        }


@dataclass(frozen=True)
class _Mark:
    start: int
    end: int  # end of the label phrase (equal to start for sections)
    label: str | None  # population type, None for a section heading
    section: str | None  # section name for headings
    criteria: str | None = None


def _find_marks(text: str) -> list[_Mark]:
    """Every population label and section heading in ``text``, in order.

    A label is a label phrase followed by a colon (anywhere in a line, so merged lines work),
    or a label phrase alone at the start of a line or table cell. A sentence such as
    "Denominator Exception(s) are determined ..." is not a label.
    """
    found: set[_Mark] = set()
    offset = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        for label, pattern in _LABEL_PATTERNS.items():
            for m in pattern.finditer(body):
                # Without a colon the phrase is a label only if it begins the line or cell:
                # "Performance Not Met (c2 equals 5 patients)" is prose.
                if ":" in m.group(0) or _HEADING_PREFIX.match(body[: m.start()].rsplit("|", 1)[-1]):
                    phrase_end = m.end() - len(m.group(0)) + len(re.sub(r"[\s:|]+$", "", m.group(0)))
                    found.add(_Mark(offset + m.start(), offset + phrase_end, label, None))
        for cell in [0] + [m.end() for m in re.finditer(r"\|", body)]:
            m = _SECTION_RE.match(body, cell)
            if m:
                keyword = re.sub(r"\s+", " ", m.group(1).lower())
                section = {"submission criteria": "submission-criteria"}.get(keyword, keyword.split()[0])
                if section in ("rationale", "clinical", "definition"):
                    section = "other"
                criteria = _CRITERIA_ID_RE.search(body)
                found.add(_Mark(offset + m.start(1), offset + m.start(1), None, section,
                                criteria.group(1) if criteria else None))
        offset += len(line)
    return sorted(found, key=lambda x: (x.start, x.label or ""))


def _block_text(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if not _NOISE_LINE.match(ln)]
    return re.sub(r"\s+", " ", " ".join(lines)).strip(" :|-")


def parse_pages(pages: dict[int, str], image_only: list[int] | None = None) -> SpecParse:
    """Parse page texts (page number -> text) into label blocks, flags and unplaced codes."""
    numbers = sorted(n for n in pages if n > 0)
    starts, parts, pos = [], [], 0
    for n in numbers:
        starts.append(pos)
        parts.append(pages[n].rstrip("\n") + "\n")
        pos += len(parts[-1])
    text = "".join(parts)

    def page_at(offset: int) -> int:
        return numbers[max(bisect.bisect_right(starts, offset) - 1, 0)] if numbers else 0

    marks = _find_marks(text)
    blocks: list[Block] = []
    flags: list[Flag] = []
    criteria: str | None = None
    section: str | None = None
    covered: list[tuple[int, int]] = []
    section_at: list[tuple[int, str | None]] = []  # (offset, section) for unplaced codes

    for i, mark in enumerate(marks):
        end = marks[i + 1].start if i + 1 < len(marks) else len(text)
        if mark.label is None:
            section = mark.section
            criteria = mark.criteria or criteria
            section_at.append((mark.start, section))
            continue
        codes: dict[str, CodeRef] = {}
        for m in CODE_RE.finditer(text, mark.end, end):
            codes.setdefault(m.group(1), CodeRef(m.group(1), page_at(m.start())))
        block = Block(
            index=len(blocks), label=mark.label,
            label_text=re.sub(r"\s+", " ", text[mark.start:mark.end]),
            page=page_at(mark.start), criteria=criteria, section=section,
            text=_block_text(text[mark.end:end]), codes=list(codes.values()),
        )
        blocks.append(block)
        covered.append((mark.start, end))
        if not block.text:
            flags.append(Flag("empty-label", block.page,
                              f"{block.label_text}: label has no text after it", block.index))
        if block.label in SINGLE_CODE_LABELS and len(block.codes) != 1:
            flags.append(Flag("block-code-count", block.page,
                              f"{block.label_text}: {len(block.codes)} codes {block.code_values}, "
                              "expected exactly 1", block.index))

    unplaced: list[CodeRef] = []
    covered_starts = [c[0] for c in covered]
    section_starts = [s[0] for s in section_at]
    for m in CODE_RE.finditer(text):
        k = bisect.bisect_right(covered_starts, m.start()) - 1
        if k >= 0 and m.start() < covered[k][1]:
            continue
        ref = CodeRef(m.group(1), page_at(m.start()))
        unplaced.append(ref)
        j = bisect.bisect_right(section_starts, m.start()) - 1
        in_section = section_at[j][1] if j >= 0 else None
        if QUALITY_CODE_RE.match(ref.code) and in_section in ("numerator", "component"):
            flags.append(Flag("unplaced-code", ref.page,
                              f"{ref.code}: quality-data code in a {in_section} section "
                              "under no population label"))
    return SpecParse(len(numbers), sorted(image_only or []), blocks, flags, unplaced)


def parse_spec_text(text: str) -> SpecParse:
    """Parse a spec text file written by ``scripts/convert_specs.py`` (page markers required)."""
    return parse_pages(split_pages(text), image_only_pages(text))
