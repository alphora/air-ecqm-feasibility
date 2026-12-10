"""Parse a spec text file into population label blocks, codes and review flags (ADR-0010).

Usage:
    uv run python scripts/parse_spec.py <measure number | path to spec text file> [--json]

A measure number such as 052 finds inputs/specs-md/*_Measure_052_*.md. The text file is made
by scripts/convert_specs.py. Prints each label block with its page and codes, the flags
(blocks that break the template, which need a PDF check) and the image-only pages (no text
layer, which must be rendered and viewed). --json prints the same for sub-agents.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility import REPO_ROOT  # noqa: E402
from feasibility.template_parser import SpecParse, parse_spec_text  # noqa: E402

SPECS_MD_DIR = REPO_ROOT / "inputs" / "specs-md"
MEASURE_NUMBER = re.compile(r"^[0-9]{3}$")


def measure_pattern(number: str) -> str:
    """Glob pattern (no directory part) for a measure's text file: 052 -> *_Measure_052_*.md"""
    return f"*_Measure_{number}_*.md"


def resolve_spec(arg: str, specs_md_dir: Path | None = None) -> Path:
    """The spec text file for ``arg``: a three-digit measure number or a file path.

    arg                             result
    052                             <specs_md_dir>/<name containing _Measure_052_>.md
    inputs/specs-md/X.md            that path (any OS separator style the OS accepts)
    C:\\repo\\inputs\\specs-md\\X.md  that path (on Windows)
    """
    if MEASURE_NUMBER.match(arg):
        specs_md_dir = specs_md_dir or SPECS_MD_DIR
        matches = sorted(specs_md_dir.glob(measure_pattern(arg)))
        if not matches:
            raise FileNotFoundError(
                f"no spec text for measure {arg} in {specs_md_dir} "
                "(run scripts/convert_specs.py first)")
        return matches[0]
    path = Path(arg)
    if not path.is_file():
        raise FileNotFoundError(f"not a file: {path}")
    return path


def _codes(values: list[str], limit: int = 8) -> str:
    if not values:
        return "(no codes)"
    if len(values) <= limit:
        return ", ".join(values)
    return f"{', '.join(values[:limit])}, ... ({len(values)} codes)"


def format_report(name: str, parse: SpecParse) -> str:
    flagged = parse.flagged_blocks()
    lines = [f"{name}: {parse.page_count} pages",
             "image-only pages: " + (", ".join(map(str, parse.image_only_pages)) or "none"),
             f"blocks ({len(parse.blocks)}):"]
    for b in parse.blocks:
        crit = f" criteria {b.criteria}" if b.criteria else ""
        pages = ",".join(map(str, b.pages))
        mark = "  FLAGGED" if b.index in flagged else ""
        lines.append(f"  [{b.index}] p{pages}{crit} {b.label}: "
                     f"{_codes(b.code_values)}{mark}")
    lines.append(f"flags ({len(parse.flags)}):")
    lines += [f"  p{f.page} {f.kind}: {f.message}" for f in parse.flags] or ["  none"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parse a spec text file into label blocks and flags.")
    parser.add_argument("spec", help="measure number (052) or path to the spec text file")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a summary")
    args = parser.parse_args(argv)
    try:
        path = resolve_spec(args.spec)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 2
    parse = parse_spec_text(path.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps({"file": path.name, **parse.to_dict()}, indent=2, ensure_ascii=False))
    else:
        print(format_report(path.name, parse))
    return 0


if __name__ == "__main__":
    sys.exit(main())
