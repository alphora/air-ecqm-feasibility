import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import terminology as t  # noqa: E402
import vsac  # noqa: E402

CPT, HCPCS, ICD = t.SYSTEM_URLS["CPT"], t.SYSTEM_URLS["HCPCS"], t.SYSTEM_URLS["ICD-10-CM"]
LIB = "ecqm-update-2026-05-14"


class FakeResolver:
    """Stands in for terminology.Resolver; no network."""

    def __init__(self, known=None, rev=None, ecqm=None, library=None, down=False):
        # known: set of (system, code) present in VSAC; rev/ecqm: code -> [(oid, name)]
        self.known, self.rev, self.ecqm = known or set(), rev or {}, ecqm or {}
        self.down = down
        self._lib = library or ({"id": None, "status": "unavailable", "message": "no key"} if down
                                else {"id": LIB, "status": "ok", "message": ""})
        self.lookups = []

    def library(self):
        return self._lib

    def lookup(self, system, code):
        self.lookups.append((system, code))
        if self.down:
            return vsac.LookupResult("unavailable", "no key", system, code)
        if (system, code) in self.known:
            return vsac.LookupResult("ok", "", system, code, True, "Disp " + code, None, "v1")
        return vsac.LookupResult("not-found", "", system, code, False)

    def _res(self, code, table, lib):
        if self.down:
            return vsac.ValueSetsForCodeResult("unavailable", "no key", code, lib)
        refs = [vsac.ValueSetRef(o, n) for o, n in table.get(code, [])]
        return vsac.ValueSetsForCodeResult("ok", "", code, lib, len(refs), refs)

    def reverse(self, code, library=None):
        return self._res(code, self.ecqm if library else self.rev, library)


def make_extract(codes, elements=None, number="052"):
    return {
        "measure": {"number": number},
        "codes": [{"id": f"K{i:03d}", "codeSystem": cs, "code": c} for i, (cs, c) in enumerate(codes, 1)],
        "dataElements": elements or [],
    }


class SystemResolutionTests(unittest.TestCase):
    def test_named_systems(self):
        # (spec name, code, expected system url)
        table = [
            ("ICD-10-CM", "J44.0", ICD), ("icd10cm", "J44.0", ICD), ("ICD 10 CM", "J44.0", ICD),
            ("CPT", "99213", CPT), ("CPT II", "4000F", CPT), ("CPT Category II", "4000F", CPT),
            ("cpt-category-ii", "4000F", CPT),
            ("HCPCS", "G0438", HCPCS), ("HCPCS Level II", "G0438", HCPCS),
            ("SNOMED CT", "123", t.SYSTEM_URLS["SNOMED"]), ("LOINC", "1-2", t.SYSTEM_URLS["LOINC"]),
            ("RxNorm", "1", t.SYSTEM_URLS["RxNorm"]), ("CVX", "88", t.SYSTEM_URLS["CVX"]),
        ]
        for name, code, url in table:
            r = t.resolve_system(name, code)
            self.assertEqual(r["system"], url, name)
            self.assertFalse(r["systemInferred"], name)
            self.assertIsNone(r["inferenceRule"])

    def test_inference(self):
        table = [
            ("G8924", HCPCS, "hcpcs-level-ii"), ("M1426", HCPCS, "hcpcs-level-ii"),
            ("G0438", HCPCS, "hcpcs-level-ii"), ("4000F", CPT, "cpt-category-ii"),
            ("99213", CPT, "cpt-5-digit"), ("J44.0", ICD, "icd-10-cm"), ("J44", ICD, "icd-10-cm"),
            ("E11.9", ICD, "icd-10-cm"),
        ]
        for cs in ("Not named in spec", "M-code (system not named in spec)", ""):
            for code, url, rule in table:
                r = t.resolve_system(cs, code)
                self.assertEqual((r["system"], r["systemInferred"], r["inferenceRule"]),
                                 (url, True, rule), (cs, code))

    def test_uninferable(self):
        r = t.resolve_system("Not named in spec", "ABC-123")
        self.assertIsNone(r["system"])
        self.assertFalse(r["systemInferred"])

    def test_quality_data_codes(self):
        for c in ("M1426", "G8924", "G9699", "4000F"):
            self.assertTrue(t.is_quality_data_code(c), c)
        for c in ("G0438", "99213", "J44.0", "E11.9"):
            self.assertFalse(t.is_quality_data_code(c), c)

    def test_newest_library(self):
        ids = ["ecqm-fhir-update-2025", "ecqm-update-2025-05-08", LIB, "cms-pre-rulemaking-ecqm-2020-05-07"]
        self.assertEqual(t.newest_ecqm_library(ids), LIB)
        self.assertIsNone(t.newest_ecqm_library(["x"]))


class CoverageTests(unittest.TestCase):
    def test_coverage_and_threshold(self):
        per = {"a": {"1", "2"}, "b": {"1", "2"}, "c": {"1"}, "d": {"3"}, "e": set()}
        eco = {"a": {"1"}, "b": {"1"}, "c": {"1"}, "d": set(), "e": set()}
        names = {"1": "One", "2": "Two", "3": "Three"}
        r = t.coverage_for_element(["a", "b", "c", "d", "e"], per, eco, names)
        self.assertEqual(r["codesInElement"], 5)
        top = {c["oid"]: c for c in r["candidates"]}
        self.assertEqual(top["1"]["codesMatched"], 3)
        self.assertAlmostEqual(top["1"]["coverage"], 0.6)
        self.assertEqual(r["candidates"][0]["oid"], "1")
        self.assertAlmostEqual(r["bestEcqmCoverage"], 0.6)
        self.assertIs(r["ecqmCovered80"], False)
        r = t.coverage_for_element(["a", "b", "c"], per, eco, names)
        self.assertAlmostEqual(r["bestEcqmCoverage"], 1.0)
        self.assertIs(r["ecqmCovered80"], True)

    def test_exactly_80_percent(self):
        per = {c: {"1"} for c in "abcd"}
        per["e"] = set()
        r = t.coverage_for_element(list("abcde"), per, dict(per), {})
        self.assertIs(r["ecqmCovered80"], True)

    def test_non_ecqm_candidate_does_not_count(self):
        per = {"a": {"1"}, "b": {"1"}}
        r = t.coverage_for_element(["a", "b"], per, {"a": set(), "b": set()}, {})
        self.assertEqual(r["candidates"][0]["coverage"], 1.0)
        self.assertFalse(r["candidates"][0]["ecqmRelease"])
        self.assertIs(r["ecqmCovered80"], False)

    def test_top_five_and_unavailable_is_unknown(self):
        per = {"a": {str(i) for i in range(8)}, "b": None}
        eco = {"a": set(), "b": None}
        r = t.coverage_for_element(["a", "b"], per, eco, {})
        self.assertEqual(len(r["candidates"]), 5)
        self.assertFalse(r["complete"])
        self.assertIsNone(r["ecqmCovered80"])  # unknown, not False

    def test_duplicate_codes_counted_once(self):
        per = {"a": {"1"}}
        r = t.coverage_for_element(["a", "a"], per, per, {})
        self.assertEqual(r["codesInElement"], 1)


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.extract = make_extract(
            [("ICD-10-CM", "J44.0"), ("ICD-10-CM", "J44.1"), ("Not named in spec", "G8924"),
             ("Not named in spec", "M1426"), ("CPT", "99213"), ("Weird", "ZZZ")],
            [{"name": "COPD dx", "category": "diagnosis", "codeIds": ["K001", "K002"]},
             {"name": "Quality", "category": "x", "codeIds": ["K003", "K004"]},
             {"name": "Age", "category": "patient-characteristic"}])
        self.rs = FakeResolver(
            known={(ICD, "J44.0"), (ICD, "J44.1"), (CPT, "99213")},
            rev={"J44.0": [("1.1", "COPD")], "J44.1": [("1.1", "COPD")],
                 "G8924": [("9.9", "FEV1 symptoms")], "99213": [("2.2", "Visit"), ("3.3", "Other")]},
            ecqm={"J44.0": [("1.1", "COPD")], "J44.1": [("1.1", "COPD")], "99213": [("2.2", "Visit")]})

    def test_analysis(self):
        doc = t.analyze_extract(self.extract, self.rs)
        codes = {c["code"]: c for c in doc["codes"]}
        self.assertEqual(codes["G8924"]["system"], HCPCS)
        self.assertTrue(codes["G8924"]["systemInferred"])
        self.assertIs(codes["G8924"]["vsac"]["inCodeSystem"], False)  # not-found, definite
        self.assertEqual(codes["G8924"]["valueSets"]["total"], 1)
        self.assertEqual(codes["G8924"]["valueSets"]["ecqmTotal"], 0)
        self.assertTrue(codes["G8924"]["qualityDataCode"])
        self.assertEqual(codes["99213"]["valueSets"]["total"], 2)
        self.assertTrue(codes["99213"]["valueSets"]["sample"][0]["ecqmRelease"])  # eCQM first
        self.assertEqual(codes["ZZZ"]["vsac"]["status"], "skipped")
        self.assertIsNone(codes["ZZZ"]["system"])
        self.assertEqual(doc["ecqmLibrary"]["id"], LIB)
        self.assertNotIn((None, "ZZZ"), self.rs.lookups)
        els = {e["name"]: e for e in doc["dataElements"]}
        self.assertEqual(set(els), {"COPD dx", "Quality"})  # element without codeIds skipped
        self.assertIs(els["COPD dx"]["ecqmCovered80"], True)
        self.assertIs(els["Quality"]["ecqmCovered80"], False)

    def test_summary_counts(self):
        doc = t.analyze_extract(self.extract, self.rs)
        s = doc["summary"]
        self.assertEqual(s["codes"], 6)
        self.assertEqual(s["inVsacCodeSystem"], 3)
        self.assertEqual(s["notInVsacCodeSystem"], 2)  # G8924, M1426; ZZZ skipped
        self.assertEqual(s["inAnyValueSet"], 4)
        self.assertEqual(s["inEcqmValueSet"], 3)
        self.assertEqual(s["qualityDataCodes"], 2)
        self.assertEqual(s["qualityDataInEcqmValueSet"], 0)
        self.assertEqual(s["dataElementsWithCodes"], 2)
        self.assertEqual(s["dataElementsEcqmCovered80"], 1)
        self.assertEqual(s["unavailable"], 0)
        self.assertEqual([i for i in doc["itemsToVerify"] if "unavailable" in i], [])
        self.assertTrue(any("ZZZ" in i for i in doc["itemsToVerify"]))
        t.validate(doc)

    def test_unavailable_is_not_not_found(self):
        doc = t.analyze_extract(self.extract, FakeResolver(down=True))
        for c in doc["codes"]:
            if c["system"]:
                self.assertEqual(c["vsac"]["status"], "unavailable")
                self.assertIsNone(c["vsac"]["inCodeSystem"])
            self.assertEqual(c["valueSets"]["status"], "unavailable")
            self.assertIsNone(c["valueSets"]["total"])
            self.assertIsNone(c["valueSets"]["ecqmTotal"])
        s = doc["summary"]
        self.assertEqual((s["inVsacCodeSystem"], s["notInVsacCodeSystem"], s["inAnyValueSet"]), (0, 0, 0))
        self.assertEqual(s["unavailable"], 6)
        self.assertEqual(s["dataElementsEcqmCovered80"], 0)
        self.assertTrue(all(e["ecqmCovered80"] is None for e in doc["dataElements"]))
        self.assertEqual(doc["ecqmLibrary"]["status"], "unavailable")
        self.assertTrue(doc["itemsToVerify"])
        t.validate(doc)

    def test_ecqm_library_not_found(self):
        rs = FakeResolver(known={(ICD, "J44.0")}, rev={"J44.0": [("1.1", "COPD")]},
                          library={"id": None, "status": "not-found", "message": "none"})
        doc = t.analyze_extract(make_extract([("ICD-10-CM", "J44.0")]), rs)
        self.assertEqual(doc["codes"][0]["valueSets"]["ecqmStatus"], "not-found")
        t.validate(doc)


class SchemaTests(unittest.TestCase):
    def test_schema_rejects_bad_doc(self):
        import jsonschema
        doc = t.analyze_extract(make_extract([("CPT", "99213")]), FakeResolver(known={(CPT, "99213")}))
        t.validate(doc)
        bad = copy.deepcopy(doc)
        bad["codes"][0]["vsac"]["status"] = "maybe"
        with self.assertRaises(jsonschema.ValidationError):
            t.validate(bad)
        bad = copy.deepcopy(doc)
        del bad["summary"]
        with self.assertRaises(jsonschema.ValidationError):
            t.validate(bad)

    def test_run_writes_validated_file(self):
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            (work / "052-extract.json").write_text(json.dumps(make_extract([("CPT", "99213")])))
            docs = t.run(["052"], work, FakeResolver(known={(CPT, "99213")}))
            out = json.loads((work / "052-terminology.json").read_text())
            self.assertEqual(out["measure"], "052")
            self.assertEqual(out, json.loads(json.dumps(docs[0])))
            self.assertEqual(t._all_numbers(work), ["052"])

    def test_no_key_run_completes(self):
        # Real resolver with no key: everything unavailable, no network attempted.
        client = vsac.VsacClient(api_key="", cache_dir=None)
        rs = t.Resolver(client, delay=0)
        doc = t.analyze_extract(make_extract([("CPT", "99213"), ("Not named in spec", "G8924")]), rs)
        t.validate(doc)
        self.assertEqual(doc["summary"]["unavailable"], 2)
        self.assertEqual(doc["ecqmLibrary"]["status"], "unavailable")
        self.assertNotIn("VSAC_API_KEY=", json.dumps(doc))

    def test_main_missing_extract(self):
        err = io.StringIO()
        orig = t.WORK_DIR
        with tempfile.TemporaryDirectory() as d:
            t.WORK_DIR = Path(d)
            try:
                with contextlib.redirect_stderr(err):
                    self.assertEqual(t.main(["999"]), 1)
            finally:
                t.WORK_DIR = orig
        self.assertIn("missing extract", err.getvalue())


class PathBuildingTests(unittest.TestCase):
    # | platform    | work dir            | extract path                     |
    # | macOS/Linux | /r/reports/work     | /r/reports/work/052-extract.json |
    # | Win "\"     | C:\r\reports\work   | C:\r\reports\work\052-extract.json |
    # | Win "/"     | C:/r/reports/work   | C:\r\reports\work\052-extract.json (PureWindowsPath normalizes) |
    def test_paths(self):
        cases = [
            (PurePosixPath("/r/reports/work"), "/r/reports/work/052-extract.json"),
            (PureWindowsPath(r"C:\r\reports\work"), r"C:\r\reports\work\052-extract.json"),
            (PureWindowsPath("C:/r/reports/work"), r"C:\r\reports\work\052-extract.json"),
        ]
        for base, expect in cases:
            self.assertEqual(str(t.extract_path(base, "052")), expect)
            self.assertEqual(t.output_path(base, "052").name, "052-terminology.json")
            self.assertEqual(t.output_path(base, "052").parent, base)


if __name__ == "__main__":
    unittest.main()
