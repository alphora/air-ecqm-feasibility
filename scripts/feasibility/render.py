"""Render a scored report as Markdown, and as a row of the summary CSV.

Output follows rubric/report-format.md and passes the repo's markdownlint config.
"""

from __future__ import annotations

import re
import textwrap

from .scoring import SEVERITIES, severity_counts

WRAP = 100

SUMMARY_COLUMNS = [
    "measure",
    "title",
    "status",
    "overall",
    "band",
    "classSetBy",
    "workload",
    "flags",
    "blockedBy",
    "C1",
    "C2",
    "C3",
    "C4",
    "C5",
    *SEVERITIES,
    "unverified",
    "specFile",
    "aiModel",
    "runDate",
]


# Inline text is scanned left to right for, in order: a code span or an existing <url>
# (kept as is), a bare URL (wrapped in <...>, markdownlint MD034), or a lone <, > or *
# (escaped, so List<Type> isn't read as HTML (MD033) and the asterisks in "99393* and
# 99394*" aren't read as emphasis (MD037)). A bare URL inside
# a Markdown link target ("](url)") is left alone, a URL in plain parentheses is linked, and
# trailing sentence punctuation stays outside the link.
_INLINE = re.compile(
    r"(?P<keep>`[^`]*`|<https?://[^\s<>]+>|<(?:mailto:)?[^\s<>@]+@[^\s<>]+>)"
    r"|(?P<url>(?<!\]\()(?<!\w)https?://[^\s<>|`)\]]*[^\s<>|`)\].,;:!?'\"])"
    # An alphabetic last label keeps versioned canonicals ("...-severity@4.0.1") out.
    r"|(?P<email>(?<!\]\()(?<!mailto:)(?<![\w.@+-])"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w.-]))"
    r"|(?P<angle>[<>*])"
)


def inline(text: str) -> str:
    """Make free text safe as inline Markdown: link bare URLs and emails, escape <, > and *."""

    def fix(m: re.Match) -> str:
        if m.group("url"):
            return f"<{m.group('url')}>"
        if m.group("email"):
            return f"<{m.group('email')}>"
        if m.group("angle"):
            return "\\" + m.group("angle")
        return m.group(0)

    return _INLINE.sub(fix, text)


def cell(value: object) -> str:
    """Make a value safe inside a Markdown table cell."""
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    text = " ".join(str(value).split())  # collapse newlines and runs of spaces
    return inline(text).replace("|", "\\|")


def table(headers: list[str], rows: list[list[object]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return lines


# Never break inside a word or at a hyphen: either would split URLs and codes.
_WRAP_OPTS = {"break_long_words": False, "break_on_hyphens": False}


def paragraph(text: str) -> list[str]:
    return textwrap.wrap(inline(" ".join(text.split())), WRAP, **_WRAP_OPTS) or [""]


def bullet(text: str, escape: bool = True) -> list[str]:
    """A wrapped list item. escape=False for our own fixed text that already uses Markdown."""
    body = " ".join(text.split())
    return textwrap.wrap(
        inline(body) if escape else body, WRAP, initial_indent="- ", subsequent_indent="  ", **_WRAP_OPTS
    )


def evidence_text(e: dict) -> str:
    text = f"{e['type']}: {e['ref']}"
    if "page" in e:
        text += f" (p. {e['page']})"
    if e.get("note"):
        text += f" — {e['note']}"
    return text


def format_evidence(items: list[dict]) -> str:
    return "; ".join(evidence_text(e) for e in items)


def finding_anchor(finding_id: str) -> str:
    """GitHub's anchor for a '#### <id>' heading: lowercase, e.g. 052-C1-03 -> 052-c1-03."""
    return finding_id.lower()


def finding_section(f: dict) -> list[str]:
    """One finding as a sub-section: ID heading, severity and confidence bullets, then text.

    Used instead of a table because GitHub pads table cells heavily.
    """
    out = [f"#### {f['id']}", ""]
    out += [f"- **Severity:** {f['severity'].capitalize()}", f"- **Confidence:** {f['confidence']}", ""]
    out += textwrap.wrap(f"**Finding:** {inline(' '.join(f['finding'].split()))}", WRAP, **_WRAP_OPTS) + [""]
    out += ["**Evidence:**", ""]
    for e in f["evidence"]:
        out += bullet(evidence_text(e))
    out.append("")
    if f.get("recommendation"):
        text = f"**Recommendation:** {inline(' '.join(f['recommendation'].split()))}"
        out += textwrap.wrap(text, WRAP, **_WRAP_OPTS) + [""]
    return out


def first_sentence(text: str) -> str:
    """The first sentence of a finding, for one-line mentions, at most 200 characters.

    A full stop after a single capital letter (an initial, as in "Elizabeth F. Juniper")
    doesn't end a sentence.
    """
    text = " ".join(text.split())
    end = re.search(r"(?<!\b[A-Z])[.!?](?=\s|$)", text)
    sentence = text[: end.start() + 1] if end else text
    if len(sentence) <= 200:
        return sentence
    cut = sentence[:200].rsplit(" ", 1)[0] if " " in sentence[:200] else sentence[:199]
    return cut.rstrip(" ,;:") + "…"


def _severity_rank(finding: dict) -> int:
    return SEVERITIES.index(finding["severity"])


SEVERITY_GUIDE = [
    "Trivial — mechanical work, no decision needed",
    "Minor — small, well-understood work",
    "Moderate — a design decision, but a known pattern exists",
    "Major — no existing pattern, significant reinterpretation or new EHR data capture",
    "Severe — blocks faithful conversion",
]


def reading_guide(config: dict, rubric: str, example: str = "052") -> list[str]:
    """The "Reading This Report" section. `rubric` is the relative path to rubric/."""
    out = ["## Reading This Report", ""]
    out += bullet(
        f"**Finding IDs** are `<measure>-<criterion>-<index>`. For example, {example}-C3-01 is the "
        f"first C3 finding for measure {example}. The index counts within one measure and one "
        "criterion, so the same index in another measure is a different finding.",
        escape=False,
    )
    out.append(f"- **Criteria** (see [the criteria]({rubric}/criteria.md)):")
    for c, name in config["criteria"].items():
        note = " — non-technical; doesn't change the score" if c == "C5" else ""
        out.append(f"  - {c} {name}{note}")
    out.append(f"- **Severity** (see [severity and scoring]({rubric}/severity-and-scoring.md)):")
    out += [f"  - {level}" for level in SEVERITY_GUIDE]
    out += bullet(
        "**Score:** the most serious C1–C4 finding sets the class. More C1–C4 work places the "
        "measure lower within its class.",
        escape=False,
    )
    out.append("")
    return out


def render_markdown(report: dict, config: dict) -> str:
    m, src, env = report["measure"], report["source"], report["environment"]
    out: list[str] = [f"# Measure {m['number']}: {m['title']}", "", "[Back to the summary](../summary.md)", ""]
    out += reading_guide(config, "../../rubric", example=m["number"])

    out += ["## Header", ""]
    out += table(
        ["Item", "Value"],
        [
            ["Measure", m["number"]],
            ["Title", m["title"]],
            ["Steward", m.get("steward")],
            ["Scoring type", m.get("scoringType")],
            ["Basis", m.get("basis")],
            ["Spec file", src.get("specFile")],
            ["Spec year", src.get("specYear")],
            ["Target program year", src["targetProgramYear"]],
            ["Substantive changes in target year", src.get("substantiveChangesInTargetYear")],
            ["US Quality Core", env["usQualityCore"]],
            ["MADiE", env["madie"]],
            ["VSAC checked", env.get("vsacAvailable")],
            ["AI model", env["aiModel"]],
            ["cqf-skills commit", env.get("cqfSkills")],
            ["Run date", env["runDate"]],
        ],
    )
    out.append("")
    if src.get("notes"):
        out += paragraph(src["notes"]) + [""]

    if report["status"] == "no-specification":
        out += ["## Status", ""]
        out += paragraph(
            "No specification document was available for this measure. "
            "It was not assessed and has no score."
        )
        out.append("")
        return "\n".join(out)

    scores = report["scores"]
    by_id = {f["id"]: f for f in report["findings"]}
    out += ["## Score", ""]
    out += [f"**{scores['overall']} / {config['maxScore']}** — {scores['band']}", ""]
    if scores["classSetBy"]:
        worst = by_id[scores["classSetBy"][0]]["severity"]
        ids = ", ".join(f"[{i}](#{finding_anchor(i)})" for i in scores["classSetBy"])
        if len(scores["classSetBy"]) == 1:
            why = f"The most serious C1–C4 finding is {worst} ({ids}), which sets the class."
        else:
            why = f"The most serious C1–C4 findings are {worst} ({ids}), which sets the class."
    else:
        why = "There are no C1–C4 findings, so the class is High."
    out += paragraph(
        f"{why} Workload is {scores['workload']} points over the C1–C4 findings; more work places "
        f"the measure lower within its class. C5 (non-technical) findings don't change the score "
        f"(ADR-0013)."
    ) + [""]
    if scores["blockedBy"]:
        out += [
            "**Blocked by a non-technical issue.** The score above is the technical effort only. "
            "The conversion can't go ahead until this is resolved:",
            "",
        ]
        for fid in scores["blockedBy"]:
            link = f"[{fid}](#{finding_anchor(fid)})"
            out += bullet(f"{link} ({by_id[fid]['severity']}): {first_sentence(by_id[fid]['finding'])}")
        out.append("")
    if scores["flags"]:
        out += ["**Flags** (non-technical concerns, reported with the score):", ""]
        for fid in scores["flags"]:
            f = by_id[fid]
            link = f"[{fid}](#{finding_anchor(fid)})"
            out += bullet(f"{link} ({f['severity']}): {first_sentence(f['finding'])}")
        out.append("")
    out += table(
        ["Criterion", "Sub-score"],
        [[f"{c}. {name}", scores["byCriterion"][c]] for c, name in config["criteria"].items()],
    )
    out.append("")

    out += ["## Summary", ""]
    out += paragraph(report.get("summary") or "No summary provided.") + [""]

    out += ["## Findings", ""]
    findings = report["findings"]
    if not findings:
        out += ["No findings.", ""]
    for criterion, name in config["criteria"].items():
        group = sorted((f for f in findings if f["criterion"] == criterion), key=lambda f: f["id"])
        if not group:
            continue
        out += [f"### {criterion}. {name}", ""]
        for f in group:
            out += finding_section(f)

    elements = report.get("dataElements", [])
    if elements:
        out += ["## Data Element Mapping", ""]
        out += table(
            ["Data element", "Spec ref", "Profile", "Element", "Code systems", "Value sets", "Status", "Findings"],
            [
                [
                    d["name"],
                    d.get("specRef"),
                    d.get("profile"),
                    d.get("element"),
                    ", ".join(d.get("codeSystems", [])),
                    ", ".join(d.get("valueSets", [])),
                    d["status"],
                    ", ".join(d.get("findingIds", [])),
                ]
                for d in elements
            ],
        )
        out.append("")

    verify = list(report.get("itemsToVerify", []))
    # Add each unverified finding, unless the assessor's own items already name it by id.
    named = " ".join(verify)
    verify += [
        f"{f['id']}: {f['finding']}"
        for f in findings
        if f["confidence"] == "unverified" and not re.search(rf"\b{re.escape(f['id'])}\b", named)
    ]
    out += ["## Items to Verify", ""]
    if verify:
        for item in verify:
            out += bullet(item)
    else:
        out.append("None.")
    out.append("")

    return "\n".join(out)


def summary_row(report: dict) -> dict:
    m, src, env = report["measure"], report["source"], report["environment"]
    row: dict = {
        "measure": m["number"],
        "title": m["title"],
        "status": report["status"],
        "specFile": src.get("specFile") or "",
        "aiModel": env["aiModel"],
        "runDate": env["runDate"],
    }
    if report["status"] == "assessed":
        scores = report["scores"]
        row.update(overall=scores["overall"], band=scores["band"], **scores["byCriterion"])
        row.update(
            classSetBy=" ".join(scores["classSetBy"]),
            workload=scores["workload"],
            flags=" ".join(scores["flags"]),
            blockedBy=" ".join(scores["blockedBy"]),
        )
        row.update(severity_counts(report["findings"]))
        row["unverified"] = sum(1 for f in report["findings"] if f["confidence"] == "unverified")
    return {col: row.get(col, "") for col in SUMMARY_COLUMNS}


def render_summary(reports: list[dict], config: dict, links: dict[str, str] | None = None) -> str:
    """The roll-up report, reports/summary.md: assessed measures ranked by score, blocked
    measures pulled out into their own section, and measures with no specification.

    `links` maps a measure number to its Markdown report, relative to the summary
    (forward slashes). Linked measure numbers make the summary easy to navigate.
    """
    links = links or {}

    def measure_cell(r: dict) -> str:
        n = r["measure"]["number"]
        return f"[{n}]({links[n]})" if n in links else n

    def id_link(r: dict, fid: str) -> str:
        n = r["measure"]["number"]
        return f"[{fid}]({links[n]}#{finding_anchor(fid)})" if n in links else fid
    assessed = [r for r in reports if r["status"] == "assessed"]
    blocked = [r for r in assessed if r["scores"]["blockedBy"]]
    ranked = sorted(
        (r for r in assessed if not r["scores"]["blockedBy"]),
        key=lambda r: (-r["scores"]["overall"], r["measure"]["number"]),
    )
    missing = sorted((r for r in reports if r["status"] != "assessed"), key=lambda r: r["measure"]["number"])

    def flags_text(r: dict) -> str:
        by_id = {f["id"]: f for f in r["findings"]}
        return "; ".join(f"{id_link(r, i)}: {first_sentence(by_id[i]['finding'])}" for i in r["scores"]["flags"])

    out = ["# Feasibility Summary", ""]
    out += reading_guide(config, "../rubric")
    out += paragraph(
        "Scores measure how hard each measure is to convert to a FHIR eCQM. The class comes from "
        "the most serious terminology, data model, CQL or MADiE finding (C1–C4), and more work "
        "places a measure lower within its class. Non-technical concerns (C5) don't change the "
        "score: serious ones are listed as flags, and blockers are listed separately below "
        "(ADR-0013)."
    ) + [""]

    out += ["## Measures by Effort Class", ""]
    if ranked:
        out += table(
            ["Measure", "Title", "Score", "Class", "Set by", "Workload", "Flags"],
            [
                [
                    measure_cell(r),
                    r["measure"]["title"],
                    r["scores"]["overall"],
                    r["scores"]["band"],
                    ", ".join(id_link(r, i) for i in r["scores"]["classSetBy"]),
                    r["scores"]["workload"],
                    flags_text(r),
                ]
                for r in ranked
            ],
        )
    else:
        out.append("None.")
    out.append("")

    out += ["## Blocked by Non-Technical Issues", ""]
    out += paragraph(
        "These measures can't be converted until a non-technical issue, such as a licence or "
        "data that doesn't exist in any EHR, is resolved. Their score is the technical effort "
        "once that happens."
    ) + [""]
    if blocked:
        rows = []
        for r in sorted(blocked, key=lambda r: r["measure"]["number"]):
            by_id = {f["id"]: f for f in r["findings"]}
            reason = "; ".join(f"{id_link(r, i)}: {first_sentence(by_id[i]['finding'])}" for i in r["scores"]["blockedBy"])
            rows.append([measure_cell(r), r["measure"]["title"], r["scores"]["overall"], r["scores"]["band"], reason])
        out += table(["Measure", "Title", "Technical score", "Class", "Blocked by"], rows)
    else:
        out.append("None.")
    out.append("")

    out += ["## Not Assessed", ""]
    if missing:
        out += table(
            ["Measure", "Title", "Reason"],
            [[measure_cell(r), r["measure"]["title"], "No specification document available"] for r in missing],
        )
    else:
        out.append("None.")
    out.append("")
    return "\n".join(out)
