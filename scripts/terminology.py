"""Deterministic terminology evidence for criterion C1 (see ADR-0006, rubric/criteria.md).

    uv run python scripts/terminology.py <n> [<n> ...] | all

Reads ``reports/work/<n>-extract.json`` and writes ``reports/work/<n>-terminology.json``
(validated against ``rubric/terminology.schema.json``). For every extract code it asks
VSAC whether the code exists in its code system, which value sets contain it, and how
many of those are in the newest eCQM release library. For every data element it finds
existing value sets covering the element's codes.

Status semantics: ``unavailable`` is never ``not-found``. Without VSAC_API_KEY the run
completes with null results and every VSAC result ``unavailable``.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path, PurePath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vsac  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
WORK_DIR = REPO_ROOT / "reports" / "work"
SCHEMA_PATH = REPO_ROOT / "rubric" / "terminology.schema.json"

SYSTEM_URLS = {
    "ICD-10-CM": "http://hl7.org/fhir/sid/icd-10-cm",
    "CPT": "http://www.ama-assn.org/go/cpt",
    "HCPCS": "http://www.cms.gov/Medicare/Coding/HCPCSReleaseCodeSets",
    "SNOMED": "http://snomed.info/sct",
    "LOINC": "http://loinc.org",
    "RxNorm": "http://www.nlm.nih.gov/research/umls/rxnorm",
    "CVX": "http://hl7.org/fhir/sid/cvx",
    "ICD-10-PCS": "http://www.cms.gov/Medicare/Coding/ICD10",
}
# normalized (lowercase alphanumerics) spec name -> key in SYSTEM_URLS
_NAME_ALIASES = {
    "icd10cm": "ICD-10-CM", "icd10": "ICD-10-CM",
    "icd10pcs": "ICD-10-PCS",
    "cpt": "CPT", "cpt4": "CPT", "cptii": "CPT", "cptcategoryii": "CPT",
    "cptcatii": "CPT", "cptcategory2": "CPT", "cpt2": "CPT",
    "hcpcs": "HCPCS", "hcpcslevelii": "HCPCS", "hcpcslevel2": "HCPCS",
    "snomedct": "SNOMED", "snomed": "SNOMED", "snomedctus": "SNOMED",
    "loinc": "LOINC", "rxnorm": "RxNorm", "cvx": "CVX",
}
# (rule name, regex, system key) in priority order
INFERENCE_RULES = [
    ("cpt-category-ii", re.compile(r"^\d{4}F$"), "CPT"),
    ("cpt-5-digit", re.compile(r"^\d{5}$"), "CPT"),
    ("hcpcs-level-ii", re.compile(r"^[A-V]\d{4}$"), "HCPCS"),
    ("icd-10-cm", re.compile(r"^[A-TV-Z]\d{2}(\.[0-9A-Z]{1,4})?$"), "ICD-10-CM"),
]
QUALITY_DATA_RES = [
    re.compile(r"^M\d{4}$"),           # HCPCS M-codes / MIPS CQM identifiers
    re.compile(r"^G[89]\d{3}$"),       # quality-reporting G-codes (G8000-G9999)
    re.compile(r"^\d{4}F$"),           # CPT Category II
]
ECQM_LIBRARY_RE = re.compile(r"^ecqm-update-(\d{4}-\d{2}-\d{2})$")
COVERAGE_THRESHOLD = 0.8
SAMPLE_SIZE = 10
TOP_CANDIDATES = 5
CALL_DELAY = 0.05  # seconds between uncached VSAC calls

CAVEATS = [
    "VSAC ValueSet?code= matches by code only (no system); reverse-lookup counts are "
    "system-agnostic and may include value sets where another code system uses the same code.",
    "'eCQM release' means value sets in the newest ecqm-update-* VSAC Library; it includes "
    "non-CMS stewards' value sets published in that release.",
    "Data-element coverage is computed from code membership only, not from clinical intent.",
]


# ------------------------------------------------------------------ pure helpers
def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def resolve_system(code_system: str, code: str) -> dict[str, Any]:
    """Return {system, systemKey, systemInferred, inferenceRule} for an extract code."""
    key = _NAME_ALIASES.get(_norm(code_system))
    if key:
        return {"system": SYSTEM_URLS[key], "systemKey": key, "systemInferred": False,
                "inferenceRule": None}
    for rule, rx, k in INFERENCE_RULES:
        if rx.match(code.strip()):
            return {"system": SYSTEM_URLS[k], "systemKey": k, "systemInferred": True,
                    "inferenceRule": rule}
    return {"system": None, "systemKey": None, "systemInferred": False, "inferenceRule": None}


def is_quality_data_code(code: str) -> bool:
    return any(rx.match(code.strip()) for rx in QUALITY_DATA_RES)


def newest_ecqm_library(ids: list[str]) -> str | None:
    dated = [(m.group(1), i) for i in ids if (m := ECQM_LIBRARY_RE.match(i))]
    return max(dated)[1] if dated else None


def extract_path(work_dir: PurePath, n: str) -> PurePath:
    return work_dir / f"{n}-extract.json"


def output_path(work_dir: PurePath, n: str) -> PurePath:
    return work_dir / f"{n}-terminology.json"


def coverage_for_element(
    code_strings: list[str], per_code_oids: dict[str, set[str] | None],
    ecqm_oids: dict[str, set[str] | None], names: dict[str, str | None],
) -> dict[str, Any]:
    """Candidate value sets for one data element.

    ``per_code_oids[code]`` is the set of OIDs containing the code (None = unavailable);
    ``ecqm_oids`` is the same restricted to the eCQM release. Coverage = codes matched /
    codes in element. ``complete`` is False when any code's lookup was unavailable, in
    which case coverage is a lower bound and ``ecqmCovered`` is null unless already met.
    """
    codes = list(dict.fromkeys(code_strings))
    counts: dict[str, int] = {}
    ecqm_counts: dict[str, int] = {}
    complete = True
    for c in codes:
        oids = per_code_oids.get(c)
        if oids is None:
            complete = False
            continue
        for o in oids:
            counts[o] = counts.get(o, 0) + 1
        for o in ecqm_oids.get(c) or ():
            ecqm_counts[o] = ecqm_counts.get(o, 0) + 1
        if ecqm_oids.get(c) is None:
            complete = False
    n = len(codes)
    ranked = sorted(counts, key=lambda o: (-counts[o], o not in ecqm_counts, names.get(o) or "", o))
    candidates = [{
        "oid": o, "name": names.get(o), "codesMatched": counts[o], "codesInElement": n,
        "coverage": round(counts[o] / n, 4) if n else 0.0, "ecqmRelease": o in ecqm_counts,
    } for o in ranked[:TOP_CANDIDATES]]
    best = max(ecqm_counts.values(), default=0)
    best_cov = round(best / n, 4) if n else 0.0
    if n and best / n >= COVERAGE_THRESHOLD:
        covered: bool | None = True
    else:
        covered = False if complete else None
    return {"codesInElement": n, "complete": complete, "candidates": candidates,
            "bestEcqmCoverage": best_cov, "ecqmCovered80": covered}


def summarize(codes: list[dict[str, Any]], elements: list[dict[str, Any]]) -> dict[str, Any]:
    def n(pred) -> int:
        return sum(1 for c in codes if pred(c))
    qd = [c for c in codes if c["qualityDataCode"]]
    return {
        "codes": len(codes),
        "inVsacCodeSystem": n(lambda c: c["vsac"]["inCodeSystem"] is True),
        "notInVsacCodeSystem": n(lambda c: c["vsac"]["inCodeSystem"] is False),
        "inAnyValueSet": n(lambda c: (c["valueSets"]["total"] or 0) >= 1),
        "inEcqmValueSet": n(lambda c: (c["valueSets"]["ecqmTotal"] or 0) >= 1),
        "qualityDataCodes": len(qd),
        "qualityDataInEcqmValueSet": sum(1 for c in qd if (c["valueSets"]["ecqmTotal"] or 0) >= 1),
        "dataElementsWithCodes": len(elements),
        "dataElementsEcqmCovered80": sum(1 for e in elements if e["ecqmCovered80"] is True),
        "unavailable": n(lambda c: "unavailable" in (c["vsac"]["status"], c["valueSets"]["status"],
                                                      c["valueSets"]["ecqmStatus"])),
    }


def items_to_verify(codes: list[dict[str, Any]], library: dict[str, Any]) -> list[str]:
    items = []
    if library["status"] == "unavailable":
        items.append("eCQM release library could not be determined (VSAC unavailable); "
                     "eCQM value-set membership is unverified for all codes.")
    lk = [c["code"] for c in codes if c["vsac"]["status"] == "unavailable"]
    rv = [c["code"] for c in codes if c["valueSets"]["status"] == "unavailable"]
    ec = [c["code"] for c in codes if c["valueSets"]["ecqmStatus"] == "unavailable"
          and library["status"] == "ok"]
    ns = [c["code"] for c in codes if c["vsac"]["status"] == "skipped"]
    for label, lst in (("VSAC code lookup unavailable", lk),
                       ("VSAC value-set reverse lookup unavailable", rv),
                       ("VSAC eCQM-library reverse lookup unavailable", ec),
                       ("code system could not be determined; code-system check skipped", ns)):
        if lst:
            items.append(f"{label} for {len(lst)} code(s): {', '.join(lst)}")
    return items


# ---------------------------------------------------------------- VSAC plumbing
class Resolver:
    """Per-run VSAC access with in-memory dedupe, call counting and a polite delay."""

    def __init__(self, client: vsac.VsacClient | None = None, delay: float = CALL_DELAY) -> None:
        self.client = client or vsac.VsacClient()
        self.delay = delay
        self.uncached = 0
        self.calls = 0
        self._lookup: dict[tuple[str, str], vsac.LookupResult] = {}
        self._rev: dict[tuple[str, str | None], vsac.ValueSetsForCodeResult] = {}
        self._library: dict[str, Any] | None = None

    def install_counter(self) -> None:
        orig = self.client._get
        client = self.client

        def counting(path: str, params: dict[str, str] | None = None):
            url = client.base + path + ("?" + urllib.parse.urlencode(params, safe=":/|") if params else "")
            self.calls += 1
            cached = False
            if client.use_cache and client.cache_dir is not None:
                try:
                    cached = client._cache_path(url).exists()
                except Exception:
                    cached = False
            if not cached:
                self.uncached += 1
                if self.delay:
                    time.sleep(self.delay)
            return orig(path, params)

        client._get = counting  # type: ignore[method-assign]

    def library(self) -> dict[str, Any]:
        if self._library is None:
            st, body, msg = self.client._get(
                "/Library", {"_count": "100", "_elements": "id,url,date"})
            if st != vsac.OK:
                self._library = {"id": None, "status": st, "message": msg}
            else:
                ids = [str(e.get("resource", {}).get("id", "")) for e in body.get("entry", [])]
                lib = newest_ecqm_library(ids)
                self._library = ({"id": lib, "status": vsac.OK, "message": ""} if lib else
                                 {"id": None, "status": vsac.NOT_FOUND,
                                  "message": "no ecqm-update-* Library found in VSAC"})
        return self._library

    def lookup(self, system: str, code: str) -> vsac.LookupResult:
        k = (system, code)
        if k not in self._lookup:
            self._lookup[k] = vsac.lookup_code(system, code, client=self.client)
        return self._lookup[k]

    def reverse(self, code: str, library: str | None = None) -> vsac.ValueSetsForCodeResult:
        k = (code, library)
        if k not in self._rev:
            self._rev[k] = vsac.value_sets_for_code(code, library, client=self.client)
        return self._rev[k]


def _vs_refs(res: vsac.ValueSetsForCodeResult) -> list[Any]:
    return res.value_sets if res.status == vsac.OK else []


def analyze_code(rc: dict[str, Any], rs: Resolver, library: dict[str, Any]) -> tuple[dict, dict]:
    """Build the output record for one extract code plus internal OID/name data."""
    code = rc["code"]
    sysinfo = resolve_system(rc.get("codeSystem", ""), code)
    if sysinfo["system"]:
        lk = rs.lookup(sysinfo["system"], code)
        vs_lookup = {"status": lk.status, "inCodeSystem": lk.exists if lk.status != vsac.UNAVAILABLE else None,
                     "display": lk.display, "version": lk.version, "message": lk.message}
        if lk.status == vsac.UNAVAILABLE:
            vs_lookup["inCodeSystem"] = None
    else:
        vs_lookup = {"status": "skipped", "inCodeSystem": None, "display": None, "version": None,
                     "message": "code system not named and not inferable from code format"}

    allr = rs.reverse(code)
    lib_id = library["id"] if library["status"] == vsac.OK else None
    if lib_id:
        ecr = rs.reverse(code, lib_id)
        eco_status, eco_total, eco_refs = ecr.status, (ecr.total if ecr.status == vsac.OK else None), _vs_refs(ecr)
        if ecr.status == vsac.OK and ecr.total is None:
            eco_total = len(eco_refs)
    else:
        eco_status, eco_total, eco_refs = vsac.UNAVAILABLE if library["status"] != vsac.NOT_FOUND else vsac.NOT_FOUND, None, []
    refs = _vs_refs(allr)
    total = (allr.total if allr.total is not None else len(refs)) if allr.status == vsac.OK else None
    eco_oids = {r.oid for r in eco_refs}
    ordered = eco_refs + [r for r in refs if r.oid not in eco_oids]
    sample = [{"oid": r.oid, "name": r.name, "ecqmRelease": r.oid in eco_oids}
              for r in ordered[:SAMPLE_SIZE]]
    rec = {
        "id": rc.get("id"), "code": code, "codeSystem": rc.get("codeSystem", ""),
        "system": sysinfo["system"], "systemInferred": sysinfo["systemInferred"],
        "inferenceRule": sysinfo["inferenceRule"],
        "qualityDataCode": is_quality_data_code(code),
        "vsac": vs_lookup,
        "valueSets": {
            "status": allr.status, "total": total,
            "ecqmStatus": eco_status, "ecqmTotal": eco_total,
            "sample": sample,
        },
    }
    internal = {
        "oids": ({r.oid for r in refs} if allr.status == vsac.OK else None),
        "ecqm": (eco_oids if eco_status == vsac.OK else None),
        "names": {r.oid: r.name for r in refs + eco_refs},
    }
    return rec, internal


def analyze_extract(extract: dict[str, Any], rs: Resolver) -> dict[str, Any]:
    library = rs.library()
    codes_out, internals = [], {}
    for rc in extract.get("codes", []):
        rec, internal = analyze_code(rc, rs, library)
        codes_out.append(rec)
        internals[rc["id"]] = (rc["code"], internal)
    per_code = {code: i["oids"] for code, i in internals.values()}
    per_ecqm = {code: i["ecqm"] for code, i in internals.values()}
    names: dict[str, str | None] = {}
    for _, i in internals.values():
        names.update(i["names"])
    elements = []
    for de in extract.get("dataElements", []):
        ids = [i for i in de.get("codeIds") or [] if i in internals]
        if not ids:
            continue
        cov = coverage_for_element([internals[i][0] for i in ids], per_code, per_ecqm, names)
        elements.append({"name": de.get("name", ""), "category": de.get("category"), **cov})
    return {
        "schemaVersion": 1,
        "measure": str((extract.get("measure") or {}).get("number", "")),
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "caveats": CAVEATS,
        "ecqmLibrary": library,
        "summary": summarize(codes_out, elements),
        "itemsToVerify": items_to_verify(codes_out, library),
        "codes": codes_out,
        "dataElements": elements,
    }


def validate(doc: dict[str, Any]) -> None:
    import jsonschema
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(doc)


def run(numbers: list[str], work_dir: Path = WORK_DIR, rs: Resolver | None = None) -> list[dict]:
    rs = rs or Resolver()
    out = []
    for n in numbers:
        extract = json.loads(Path(extract_path(work_dir, n)).read_text(encoding="utf-8"))
        doc = analyze_extract(extract, rs)
        validate(doc)
        Path(output_path(work_dir, n)).write_text(
            json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.append(doc)
    return out


def _all_numbers(work_dir: Path) -> list[str]:
    return sorted(p.name[: -len("-extract.json")] for p in work_dir.glob("*-extract.json"))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("usage: terminology.py <n> [<n> ...] | all", file=sys.stderr)
        return 2
    numbers = _all_numbers(WORK_DIR) if args == ["all"] else args
    if not numbers:
        print(f"no extracts found in {WORK_DIR}", file=sys.stderr)
        return 1
    missing = [n for n in numbers if not Path(extract_path(WORK_DIR, n)).exists()]
    if missing:
        print(f"missing extract(s): {', '.join(missing)}", file=sys.stderr)
        return 1
    rs = Resolver()
    rs.install_counter()
    t0 = time.time()
    docs = run(numbers, WORK_DIR, rs)
    for d in docs:
        s = d["summary"]
        print(f"{d['measure']}: codes={s['codes']} inVsacCodeSystem={s['inVsacCodeSystem']} "
              f"inAnyValueSet={s['inAnyValueSet']} inEcqmVS={s['inEcqmValueSet']} "
              f"qualityData={s['qualityDataCodes']}(inEcqm {s['qualityDataInEcqmValueSet']}) "
              f"elements>=80%eCQM={s['dataElementsEcqmCovered80']}/{s['dataElementsWithCodes']} "
              f"unavailable={s['unavailable']}")
        for it in d["itemsToVerify"]:
            print(f"  verify: {it}")
    lib = docs[0]["ecqmLibrary"]
    print(f"eCQM library: {lib['id'] or lib['status']}; VSAC calls={rs.calls} "
          f"uncached={rs.uncached}; {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
