"""Look up one measure in the MIPS measure-list CSV (inputs/measure-list/*.csv).

    uv run python scripts/measure_info.py <quality-number>

The CSV has a two-row header: row 1 holds group headers ("Measure Details",
"Collection Type(s)"), row 2 holds the column names. Data starts on row 3. Flags use
``X`` (yes), ``-`` (no) and ``N/A`` (not applicable). Prints JSON; exit 1 if the
measure is not found.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path, PurePath
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
LIST_DIR = REPO_ROOT / "inputs" / "measure-list"

COLLECTION_COLUMNS = {
    "medicarePartBClaims": "Medicare Part B Claims",
    "csv": "CSV",
    "ecqm": "eCQM",
    "medicareCqm": "Medicare CQM",
    "medicareEcqm": "Medicare eCQM",
    "administrativeClaims": "Administrative Claims",
    "mipsCqm": "MIPS CQM",
}


def find_csv(list_dir: PurePath) -> Path:
    """Return the single *.csv in ``list_dir``; raise FileNotFoundError / ValueError."""
    found = sorted(Path(list_dir).glob("*.csv"))
    if not found:
        raise FileNotFoundError(f"no .csv file in {list_dir}")
    if len(found) > 1:
        raise ValueError(f"expected one .csv in {list_dir}, found {len(found)}")
    return found[0]


def program_year(file_name: str) -> int | None:
    """Year from the file name, preferring one that follows 'MIPS' (else first 20xx)."""
    name = re.split(r"[\\/]", file_name)[-1]
    m = re.search(r"MIPS\s+(20\d\d)", name) or re.search(r"(20\d\d)", name)
    return int(m.group(1)) if m else None


def _clean(v: str | None) -> str:
    return (v or "").strip()


def to_flag(raw: str | None) -> bool | None:
    """X -> True, '-' -> False, N/A or blank -> None."""
    v = _clean(raw)
    if v.upper() == "X":
        return True
    if v == "-":
        return False
    return None


def to_marker(raw: str | None) -> bool:
    """Marker-only columns (2027 changes): X -> True, blank / anything else -> False."""
    return _clean(raw).upper() == "X"


def to_value(raw: str | None) -> str | None:
    """Identifier-like text: N/A, '-' and blank -> None."""
    v = _clean(raw)
    return None if v.upper() in ("", "N/A", "-") else v


def high_priority(raw: str | None) -> tuple[bool | None, str | None]:
    """'!\\n(Outcome)' / 'Outcome\\nX' -> (True, 'Outcome'); '-' -> (False, None)."""
    v = _clean(raw)
    if v in ("", "N/A"):
        return None, None
    if v == "-":
        return False, None
    m = re.search(r"\(([^)]+)\)", v)
    kind = m.group(1).strip() if m else _clean(re.sub(r"[!X]", "", v, flags=re.I)) or None
    return True, kind


def _norm_q(q: str) -> str:
    q = _clean(q)
    return q.lstrip("0") or "0" if q.isdigit() else q.upper()


def read_rows(csv_path: PurePath) -> list[dict[str, str]]:
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if len(rows) < 2:
        raise ValueError("measure-list CSV needs a 2-row header")
    names = [_clean(n).replace("\n", " ") for n in rows[1]]
    out = []
    for r in rows[2:]:
        if not any(_clean(c) for c in r):
            continue
        out.append({n: r[i] if i < len(r) else "" for i, n in enumerate(names) if n})
    return out


def lookup(csv_path: PurePath, number: str) -> dict[str, Any] | None:
    want = _norm_q(number)
    for row in read_rows(csv_path):
        if _norm_q(row.get("Quality Number (Q#)", "")) != want:
            continue
        hp, hp_kind = high_priority(row.get("High Priority"))
        raw = {k: v for k, v in row.items() if k}
        return {
            "qualityNumber": _clean(row.get("Quality Number (Q#)")),
            "programYear": program_year(PurePath(csv_path).name),
            "title": _clean(row.get("Measure Title")),
            "cmsEcqmId": to_value(row.get("CMS eCQM ID")),
            "ecqmCbe": to_value(row.get("eCQM CBE")),
            "cbe": to_value(row.get("CBE")),
            "measureType": to_value(row.get("Measure Type")),
            "highPriority": hp,
            "highPriorityType": hp_kind,
            "steward": to_value(row.get("Primary Measure Steward")),
            "coreMeasure": to_flag(row.get("Core Measure")),
            "appropriateUse": to_flag(row.get("Appropriate Use")),
            "collectionTypes": {k: to_flag(row.get(c)) for k, c in COLLECTION_COLUMNS.items()},
            "substantiveChanges2027": to_marker(row.get("Substantive changes to measures-2027")),
            "new2027": to_marker(row.get("New measures-2027")),
            "raw": raw,
        }
    return None


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: measure_info.py <quality-number>", file=sys.stderr)
        return 2
    try:
        path = find_csv(LIST_DIR)
        info = lookup(path, args[0])
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if info is None:
        print(f"Quality Number {args[0]} not found in {path.name}", file=sys.stderr)
        return 1
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
