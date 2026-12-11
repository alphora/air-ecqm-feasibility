import contextlib
import io
import json
import os
import socket
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import vsac  # noqa: E402

SECRET = "s3cr3t-test-key-do-not-leak"
SNOMED = "http://snomed.info/sct"


class FakeResp:
    def __init__(self, body):
        self._raw = body if isinstance(body, bytes) else json.dumps(body).encode()

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, body=None):
    raw = json.dumps(body or {}).encode()
    return urllib.error.HTTPError("http://x", code, "err", {}, io.BytesIO(raw))


class FakeOpener:
    """Replays a scripted list of responses (dict body, or an Exception to raise)."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []

    def open(self, req, timeout=None):
        self.requests.append((req.full_url, dict(req.header_items()), timeout))
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeResp(item)


def params(**kw):
    out = []
    for k, v in kw.items():
        key = "valueBoolean" if isinstance(v, bool) else "valueString"
        out.append({"name": k, "valueString" if key == "valueString" else key: v})
    return {"resourceType": "Parameters", "parameter": out}


class VsacTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Path(self.tmp.name) / "cache"
        self.sleeps = []
        old = vsac._sleep
        vsac._sleep = self.sleeps.append
        self.addCleanup(lambda: setattr(vsac, "_sleep", old))

    def client(self, script, key=SECRET, use_cache=False):
        self.opener = FakeOpener(script)
        return vsac.VsacClient(base="https://vsac.test/fhir", api_key=key, cache_dir=self.cache,
                               use_cache=use_cache, opener=self.opener)


class TestLookup(VsacTestBase):
    def test_ok(self):
        c = self.client([params(display="COPD", version="v1")])
        r = c.lookup_code(SNOMED, "13645005")
        self.assertEqual((r.status, r.exists, r.display, r.version), ("ok", True, "COPD", "v1"))
        url, headers, timeout = self.opener.requests[0]
        self.assertIn("/CodeSystem/$lookup?system=http://snomed.info/sct&code=13645005", url)
        self.assertTrue(headers["Authorization"].startswith("Basic "))
        self.assertEqual(timeout, vsac.DEFAULT_TIMEOUT)

    def test_not_found(self):
        r = self.client([http_error(404, {"issue": [{"diagnostics": "no such code"}]})]).lookup_code(SNOMED, "0")
        self.assertEqual((r.status, r.exists), ("not-found", False))
        self.assertIn("no such code", r.message)

    def test_auth_failure_is_unavailable_without_key_in_message(self):
        for code in (401, 403):
            r = self.client([http_error(code)]).lookup_code(SNOMED, "1")
            self.assertEqual(r.status, "unavailable")
            self.assertIn("authentication failed", r.message)
            self.assertNotIn(SECRET, json.dumps(vars(r)))
            self.assertIsNone(r.exists)

    def test_retry_500_then_success(self):
        c = self.client([http_error(500), http_error(429), params(display="ok")])
        r = c.lookup_code(SNOMED, "1")
        self.assertEqual(r.status, "ok")
        self.assertEqual(len(self.opener.requests), 3)
        self.assertEqual(self.sleeps, [1, 2])

    def test_persistent_500_is_unavailable_after_three_tries(self):
        c = self.client([http_error(503)] * 3)
        r = c.lookup_code(SNOMED, "1")
        self.assertEqual(r.status, "unavailable")
        self.assertEqual(len(self.opener.requests), 3)
        self.assertIsNone(r.exists)

    def test_timeout_is_unavailable(self):
        r = self.client([socket.timeout("timed out")] * 3).lookup_code(SNOMED, "1")
        self.assertEqual(r.status, "unavailable")
        self.assertIsNone(r.exists)

    def test_url_error_is_unavailable(self):
        r = self.client([urllib.error.URLError("dns")] * 3).lookup_code(SNOMED, "1")
        self.assertEqual(r.status, "unavailable")

    def test_other_4xx_is_unavailable_not_retried(self):
        c = self.client([http_error(400)])
        self.assertEqual(c.lookup_code(SNOMED, "1").status, "unavailable")
        self.assertEqual(len(self.opener.requests), 1)

    def test_redirect_is_unavailable(self):
        self.assertEqual(self.client([http_error(302)]).lookup_code(SNOMED, "1").status, "unavailable")

    def test_missing_key_makes_no_request(self):
        for key in ("", None):
            old = os.environ.pop("VSAC_API_KEY", None)
            self.addCleanup(lambda o=old: o is not None and os.environ.__setitem__("VSAC_API_KEY", o))
            c = self.client([], key=key)
            r = c.lookup_code(SNOMED, "1")
            self.assertEqual(r.status, "unavailable")
            self.assertIn("VSAC_API_KEY", r.message)
            self.assertEqual(self.opener.requests, [])

    def test_non_json_is_unavailable(self):
        self.assertEqual(self.client([b"<html>login</html>"]).lookup_code(SNOMED, "1").status, "unavailable")


class TestOperations(VsacTestBase):
    def test_code_systems_paging(self):
        def page(names, total):
            return {"total": total, "entry": [
                {"resource": {"name": n, "url": "u/" + n, "version": "1"}} for n in names]}
        c = self.client([page(["A", "B"], 3), page(["C"], 3)])
        r = c.code_systems()
        self.assertEqual([x.name for x in r.code_systems], ["A", "B", "C"])
        self.assertIn("_offset=2", self.opener.requests[1][0])

    def test_value_set_metadata(self):
        c = self.client([{"name": "N", "title": "T", "version": "20190315", "status": "active",
                          "publisher": "NCQA"}])
        r = c.value_set("1.2.3")
        self.assertEqual((r.status, r.name, r.version, r.value_set_status, r.steward),
                         ("ok", "N", "20190315", "active", "NCQA"))

    def test_value_set_not_found(self):
        self.assertEqual(self.client([http_error(404)]).value_set("9.9").status, "not-found")

    def test_expand_paging(self):
        def page(codes, total):
            return {"expansion": {"total": total, "contains": [
                {"system": SNOMED, "code": c, "display": "d" + c} for c in codes]}}
        c = self.client([page(["1", "2"], 3), page(["3"], 3)])
        r = c.expand("1.2.3")
        self.assertEqual((r.status, r.total, [x.code for x in r.codes]), ("ok", 3, ["1", "2", "3"]))
        self.assertIn("offset=2", self.opener.requests[1][0])

    def test_expand_failure_midway_is_unavailable_with_no_partial_codes(self):
        first = {"expansion": {"total": 3, "contains": [{"system": "s", "code": "1"}]}}
        r = self.client([first] + [http_error(500)] * 3).expand("1.2.3")
        self.assertEqual((r.status, r.codes), ("unavailable", []))

    def test_in_value_set_true_false_notfound(self):
        t = self.client([params(result=True, display="x")]).in_value_set("1.2", SNOMED, "1")
        self.assertEqual((t.status, t.member), ("ok", True))
        f = self.client([params(result=False, message="nope")]).in_value_set("1.2", SNOMED, "1")
        self.assertEqual((f.status, f.member, f.message), ("ok", False, "nope"))
        n = self.client([http_error(404)]).in_value_set("9.9", SNOMED, "1")
        self.assertEqual((n.status, n.member), ("not-found", None))
        u = self.client([http_error(500)] * 3).in_value_set("1.2", SNOMED, "1")
        self.assertEqual((u.status, u.member), ("unavailable", None))

    def test_value_sets_for_code(self):
        body = {"total": 1, "entry": [{"resource": {"id": "1.2.3-20200101", "name": "N",
                                                    "version": "20200101", "publisher": "P"}}]}
        r = self.client([body]).value_sets_for_code("99213", library="lib")
        self.assertEqual([(v.oid, v.name) for v in r.value_sets], [("1.2.3", "N")])
        self.assertIn("library=lib", self.opener.requests[0][0])


class TestCache(VsacTestBase):
    def test_cache_hit_avoids_second_request(self):
        c = self.client([params(display="COPD")], use_cache=True)
        self.assertEqual(c.lookup_code(SNOMED, "1").display, "COPD")
        self.assertEqual(c.lookup_code(SNOMED, "1").display, "COPD")
        self.assertEqual(len(self.opener.requests), 1)

    def test_no_cache_bypasses(self):
        c = self.client([params(display="a"), params(display="b")], use_cache=False)
        c.lookup_code(SNOMED, "1")
        self.assertEqual(c.lookup_code(SNOMED, "1").display, "b")
        self.assertFalse(self.cache.exists())

    def test_errors_not_cached(self):
        c = self.client([http_error(404), params(display="now")], use_cache=True)
        self.assertEqual(c.lookup_code(SNOMED, "1").status, "not-found")
        self.assertEqual(c.lookup_code(SNOMED, "1").status, "ok")

    def test_key_never_in_cache_or_messages(self):
        c = self.client([params(display="x"), http_error(401), http_error(500), http_error(500),
                         http_error(500)], use_cache=True)
        results = [c.lookup_code(SNOMED, "1"), c.lookup_code(SNOMED, "2"), c.lookup_code(SNOMED, "3")]
        files = list(self.cache.glob("*"))
        self.assertEqual(len(files), 1)
        for f in files:
            text = f.read_text()
            self.assertNotIn(SECRET, text)
            self.assertNotIn("Authorization", text)
        for r in results:
            self.assertNotIn(SECRET, json.dumps(vars(r)))

    def test_scrub_removes_key(self):
        c = self.client([])
        self.assertNotIn(SECRET, c._scrub(f"boom {SECRET}"))


def uts_page(rows, total=None):
    """A UTS /search/current response; rows are (code, name) pairs."""
    return {"pageSize": 100, "pageNumber": 1, "result": {
        "classType": "searchResults", "recCount": len(rows) if total is None else total,
        "results": [{"ui": c, "rootSource": "LNC", "uri": "https://uts.test/x/" + c, "name": n}
                    for c, n in rows]}}


UTS_ACT = uts_page([
    ("MTHU054736", "Asthma Control Test"),
    ("LP186136-0", "Asthma Control Test"),
    ("MTHU854718", "Asthma Control Test (ACT)"),
    ("82674-3", "Asthma Control Test:-:4W:^Patient:-:ACT"),
    ("82674-3", "Asthma Control Test (duplicate atom)"),
])


class TestSearchSystems(unittest.TestCase):
    def test_mapping_table(self):
        # name given          -> (canonical, UTS sab, system URI)
        table = {
            "LOINC": ("LOINC", "LNC", "http://loinc.org"),
            "loinc": ("LOINC", "LNC", "http://loinc.org"),
            "LNC": ("LOINC", "LNC", "http://loinc.org"),
            "SNOMED": ("SNOMED", "SNOMEDCT_US", "http://snomed.info/sct"),
            "snomedct": ("SNOMED", "SNOMEDCT_US", "http://snomed.info/sct"),
            "SNOMEDCT_US": ("SNOMED", "SNOMEDCT_US", "http://snomed.info/sct"),
            "ICD10CM": ("ICD10CM", "ICD10CM", "http://hl7.org/fhir/sid/icd-10-cm"),
            "ICD-10-CM": ("ICD10CM", "ICD10CM", "http://hl7.org/fhir/sid/icd-10-cm"),
            "CPT": ("CPT", "CPT", "http://www.ama-assn.org/go/cpt"),
            "HCPCS": ("HCPCS", "HCPCS", "http://www.cms.gov/Medicare/Coding/HCPCSReleaseCodeSets"),
            "RXNORM": ("RXNORM", "RXNORM", "http://www.nlm.nih.gov/research/umls/rxnorm"),
            "http://loinc.org": ("LOINC", "LNC", "http://loinc.org"),
            "http://snomed.info/sct/": ("SNOMED", "SNOMEDCT_US", "http://snomed.info/sct"),
        }
        for name, want in table.items():
            self.assertEqual(vsac.resolve_search_system(name), want, name)

    def test_every_system_has_a_uri_and_sab(self):
        for name, (sab, uri) in vsac.SEARCH_SYSTEMS.items():
            self.assertEqual(vsac.resolve_search_system(name), (name, sab, uri))

    def test_unsupported_system_lists_choices(self):
        for bad in ("", "bogus", "UMLS"):
            with self.assertRaises(ValueError) as cm:
                vsac.resolve_search_system(bad)
            self.assertIn("LOINC", str(cm.exception))


class TestSearch(VsacTestBase):
    def test_request_building(self):
        c = self.client([UTS_ACT])
        c.search("asthma control test", "LOINC", confirm=0)
        url, headers, timeout = self.opener.requests[0]
        parts = urllib.parse.urlsplit(url)
        self.assertEqual(f"{parts.scheme}://{parts.netloc}{parts.path}",
                         "https://uts-ws.nlm.nih.gov/rest/search/current")
        q = urllib.parse.parse_qs(parts.query)
        self.assertEqual(q["string"], ["asthma control test"])
        self.assertEqual(q["sabs"], ["LNC"])
        self.assertEqual(q["returnIdType"], ["code"])
        self.assertEqual(q["apiKey"], [SECRET])
        self.assertNotIn("Authorization", headers)  # UTS takes the key in the query only
        self.assertEqual(timeout, vsac.DEFAULT_TIMEOUT)

    def test_sab_follows_system(self):
        for system, sab in (("SNOMED", "SNOMEDCT_US"), ("RXNORM", "RXNORM"), ("ICD10CM", "ICD10CM")):
            c = self.client([uts_page([])])
            c.search("x", system, confirm=0)
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.opener.requests[0][0]).query)
            self.assertEqual(q["sabs"], [sab])

    def test_parse_drops_metathesaurus_and_duplicates(self):
        r = self.client([UTS_ACT]).search("asthma control test", "LOINC", confirm=0)
        self.assertEqual(r.status, "ok")
        self.assertEqual((r.query, r.system, r.system_uri, r.source),
                         ("asthma control test", "LOINC", "http://loinc.org", "UTS"))
        self.assertEqual(r.total, 5)
        self.assertEqual([h.code for h in r.hits], ["LP186136-0", "82674-3"])
        self.assertEqual([h.kind for h in r.hits], ["part", None])
        self.assertEqual(r.hits[1].display, "Asthma Control Test:-:4W:^Patient:-:ACT")
        self.assertEqual({h.system for h in r.hits}, {"http://loinc.org"})
        self.assertTrue(all(h.vsac is None for h in r.hits))

    def test_kind_only_set_for_loinc(self):
        r = self.client([uts_page([("LP1-1", "x")])]).search("x", "SNOMED", confirm=0)
        self.assertIsNone(r.hits[0].kind)

    def test_limit_applies_after_filtering(self):
        rows = [("MTHU1", "m")] + [(f"{i}-0", f"n{i}") for i in range(1, 6)]
        r = self.client([uts_page(rows)]).search("n", "LOINC", limit=3, confirm=0)
        self.assertEqual([h.code for h in r.hits], ["1-0", "2-0", "3-0"])

    def test_pages_until_limit_reached(self):
        page1 = uts_page([("MTHU1", "m"), ("MTHU2", "m")], total=4)
        page2 = uts_page([("1-0", "a"), ("2-0", "b")], total=4)
        c = self.client([page1, page2])
        r = c.search("n", "LOINC", limit=2, confirm=0)
        self.assertEqual([h.code for h in r.hits], ["1-0", "2-0"])
        qs = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["pageNumber"]
              for u, _, _ in self.opener.requests]
        self.assertEqual(qs, [["1"], ["2"]])

    def test_stops_when_all_results_fetched(self):
        c = self.client([uts_page([("MTHU1", "m")], total=1)])
        r = c.search("n", "LOINC", confirm=0)
        self.assertEqual(len(self.opener.requests), 1)
        self.assertEqual(r.status, "not-found")

    def test_empty_results_is_not_found_not_unavailable(self):
        r = self.client([uts_page([])]).search("positive airway pressure adherence", "SNOMED")
        self.assertEqual((r.status, r.hits, r.total), ("not-found", [], 0))
        self.assertIn("every word", r.message)
        self.assertEqual(len(self.opener.requests), 1)  # nothing to confirm

    def test_only_metathesaurus_hits_is_not_found(self):
        r = self.client([uts_page([("MTHU1", "m")])]).search("x", "LOINC")
        self.assertEqual((r.status, r.hits), ("not-found", []))

    def test_http_errors_are_unavailable(self):
        for code in (401, 403, 400, 404):
            r = self.client([http_error(code, {"message": "nope"})]).search("x", "LOINC")
            self.assertEqual((r.status, r.hits), ("unavailable", []), code)
            self.assertNotIn(SECRET, json.dumps(dataclasses_asdict(r)))
        r = self.client([http_error(401)]).search("x", "LOINC")
        self.assertIn("authentication failed", r.message)
        self.assertIn("UTS", r.message)

    def test_retry_then_give_up(self):
        r = self.client([http_error(503)] * 3).search("x", "LOINC")
        self.assertEqual(r.status, "unavailable")
        self.assertEqual(len(self.opener.requests), 3)
        self.assertEqual(self.sleeps, [1, 2])

    def test_network_error_is_unavailable(self):
        r = self.client([urllib.error.URLError(f"dns for {SECRET}")] * 3).search("x", "LOINC")
        self.assertEqual(r.status, "unavailable")
        self.assertNotIn(SECRET, r.message)

    def test_unexpected_or_non_json_response_is_unavailable(self):
        for body in ({"unexpected": True}, b"<html>", {"result": []}):
            r = self.client([body]).search("x", "LOINC")
            self.assertEqual((r.status, r.hits), ("unavailable", []))

    def test_missing_key_makes_no_request(self):
        r = self.client([], key="").search("x", "LOINC")
        self.assertEqual(r.status, "unavailable")
        self.assertIn("VSAC_API_KEY", r.message)
        self.assertEqual(self.opener.requests, [])

    def test_bad_arguments_raise(self):
        c = self.client([])
        with self.assertRaises(ValueError):
            c.search("x", "bogus")
        with self.assertRaises(ValueError):
            c.search("   ", "LOINC")
        self.assertEqual(self.opener.requests, [])

    # -- confirmation against VSAC
    def test_confirm_first_n_hits(self):
        rows = [(f"{i}-0", f"n{i}") for i in range(1, 5)]
        c = self.client([uts_page(rows), params(display="One", inactive=False),
                         http_error(404)])
        r = c.search("n", "LOINC", confirm=2)
        self.assertEqual(len(self.opener.requests), 3)
        lookup_url = self.opener.requests[1][0]
        self.assertIn("/CodeSystem/$lookup?system=http://loinc.org&code=1-0", lookup_url)
        self.assertEqual(r.hits[0].vsac,
                         {"status": "ok", "display": "One", "code_status": "active"})
        self.assertEqual(r.hits[1].vsac["status"], "not-found")
        self.assertIsNone(r.hits[2].vsac)
        self.assertIsNone(r.hits[3].vsac)

    def test_confirm_zero_makes_no_lookups(self):
        c = self.client([uts_page([("1-0", "n")])])
        r = c.search("n", "LOINC", confirm=0)
        self.assertEqual(len(self.opener.requests), 1)
        self.assertIsNone(r.hits[0].vsac)

    def test_confirm_failure_keeps_the_hit(self):
        c = self.client([uts_page([("1-0", "n")])] + [http_error(500)] * 3)
        r = c.search("n", "LOINC", confirm=1)
        self.assertEqual(r.status, "ok")
        self.assertEqual(r.hits[0].vsac["status"], "unavailable")

    def test_confirm_skips_hits_beyond_limit(self):
        rows = [(f"{i}-0", "n") for i in range(1, 6)]
        c = self.client([uts_page(rows), params(display="a")])
        c.search("n", "LOINC", limit=1, confirm=10)
        self.assertEqual(len(self.opener.requests), 2)


def dataclasses_asdict(obj):
    import dataclasses
    return dataclasses.asdict(obj)


class TestSearchKeyHandling(VsacTestBase):
    """The key must be in the UTS request URL, and nowhere else."""

    def test_key_not_in_cache_path_or_content(self):
        echoed = uts_page([("1-0", "n")])
        echoed["partialSearch"] = f"https://uts.test/search?apiKey={SECRET}&string=n"
        c = self.client([echoed, params(display="n")], use_cache=True)
        c.search("n", "LOINC", confirm=1)
        files = list(self.cache.glob("*"))
        self.assertEqual(len(files), 2)  # the search and the lookup
        for f in files:
            self.assertNotIn(SECRET, f.name)
            self.assertNotIn(SECRET, str(f))
            self.assertNotIn("apiKey", f.name)
            text = f.read_text()
            self.assertNotIn(SECRET, text)
            self.assertNotIn(urllib.parse.quote(SECRET, safe=""), text)
        cached = [json.loads(f.read_text()) for f in files]
        search_entry = next(e for e in cached if "search/current" in e["url"])
        self.assertNotIn("apiKey", search_entry["url"])
        self.assertIn("string=n", search_entry["url"])

    def test_cache_key_is_url_without_key(self):
        c = self.client([uts_page([("1-0", "n")])], use_cache=True)
        c.search("n", "LOINC", confirm=0)
        q = urllib.parse.urlencode({"string": "n", "sabs": "LNC", "returnIdType": "code",
                                    "pageSize": str(vsac.UTS_PAGE), "pageNumber": "1"})
        expect = c._cache_path(f"https://uts-ws.nlm.nih.gov/rest/search/current?{q}")
        self.assertTrue(expect.exists())

    def test_cache_shared_across_keys(self):
        self.client([uts_page([("1-0", "n")])], key="key-one", use_cache=True).search(
            "n", "LOINC", confirm=0)
        c2 = self.client([], key="key-two", use_cache=True)
        r = c2.search("n", "LOINC", confirm=0)
        self.assertEqual(r.hits[0].code, "1-0")
        self.assertEqual(self.opener.requests, [])

    def test_second_search_served_from_cache(self):
        c = self.client([uts_page([("1-0", "n")])], use_cache=True)
        c.search("n", "LOINC", confirm=0)
        r = c.search("n", "LOINC", confirm=0)
        self.assertEqual(len(self.opener.requests), 1)
        self.assertEqual(r.hits[0].code, "1-0")

    def test_no_cache_bypasses_and_writes_nothing(self):
        c = self.client([uts_page([("1-0", "n")]), uts_page([("2-0", "m")])], use_cache=False)
        c.search("n", "LOINC", confirm=0)
        r = c.search("n", "LOINC", confirm=0)
        self.assertEqual(r.hits[0].code, "2-0")
        self.assertFalse(self.cache.exists())

    def test_errors_not_cached(self):
        c = self.client([http_error(500)] * 3 + [uts_page([("1-0", "n")])], use_cache=True)
        self.assertEqual(c.search("n", "LOINC", confirm=0).status, "unavailable")
        self.assertEqual(c.search("n", "LOINC", confirm=0).status, "ok")

    def test_key_not_in_errors_or_reprs(self):
        # The server echoes the key (plain and URL-encoded) in an error body.
        odd = "k3y/with+odd&chars="
        quoted = urllib.parse.quote(odd, safe="")
        body = {"message": f"bad apiKey={quoted} / {odd}"}
        cases = [
            [http_error(400, body)],
            [http_error(401, body)],
            [http_error(500, body)] * 3,
            [urllib.error.URLError(f"https://uts.test/?apiKey={odd}")] * 3,
            [socket.timeout(odd)] * 3,
        ]
        for script in cases:
            c = self.client(script, key=odd, use_cache=True)
            r = c.search("n", "LOINC")
            blob = repr(r) + str(dataclasses_asdict(r)) + json.dumps(dataclasses_asdict(r))
            self.assertNotIn(odd, blob)
            self.assertNotIn(quoted, blob)
            self.assertNotIn(urllib.parse.quote_plus(odd), blob)
        self.assertFalse(self.cache.exists())

    def test_scrub_covers_encoded_key(self):
        c = self.client([], key="a b&c")
        text = c._scrub("x a b&c y a%20b%26c z a+b%26c")
        self.assertEqual(text, "x *** y *** z ***")

    def test_key_not_in_client_repr_of_request_failure(self):
        c = self.client([urllib.error.URLError("boom")] * 3)
        r = c.search("n", "LOINC")
        self.assertNotIn(SECRET, repr(r))
        self.assertIn("URLError", r.message)


class TestSearchCli(VsacTestBase):
    def run_cli(self, argv, script, key=SECRET):
        made = {}
        real = vsac.VsacClient

        def factory(**kw):
            made.update(kw)
            self.opener = FakeOpener(script)
            return real(base="https://vsac.test/fhir", api_key=key,
                        cache_dir=self.cache, opener=self.opener, **kw)

        out = io.StringIO()
        with mock.patch.object(vsac, "VsacClient", factory), contextlib.redirect_stdout(out):
            code = vsac.main(argv)
        return code, json.loads(out.getvalue()), made

    def test_json_shape_and_exit_zero(self):
        script = [UTS_ACT, params(display="Asthma Control Test [ACT]", inactive=False)]
        code, doc, made = self.run_cli(
            ["search", "asthma control test", "--system", "LOINC", "--limit", "20",
             "--confirm", "1"], script)
        self.assertEqual(code, 0)
        self.assertEqual(doc["query"], "asthma control test")
        self.assertEqual(doc["system"], "LOINC")
        self.assertEqual(doc["source"], "UTS")
        self.assertEqual(doc["hits"][0]["code"], "LP186136-0")
        self.assertEqual(doc["hits"][0]["system"], "http://loinc.org")
        self.assertEqual(doc["hits"][0]["vsac"]["display"], "Asthma Control Test [ACT]")
        self.assertEqual(made, {"use_cache": True})
        self.assertNotIn(SECRET, json.dumps(doc))

    def test_no_cache_flag(self):
        _, _, made = self.run_cli(["--no-cache", "search", "x", "--system", "LOINC"],
                                  [uts_page([])])
        self.assertEqual(made, {"use_cache": False})

    def test_empty_exits_one_and_unavailable_exits_two(self):
        code, doc, _ = self.run_cli(["search", "x", "--system", "SNOMED"], [uts_page([])])
        self.assertEqual((code, doc["status"], doc["hits"]), (1, "not-found", []))
        code, doc, _ = self.run_cli(["search", "y", "--system", "SNOMED"], [http_error(401)])
        self.assertEqual((code, doc["status"]), (2, "unavailable"))

    def test_bad_arguments_exit_two(self):
        for argv in (["search", "x", "--system", "bogus"],
                     ["search", "x"],
                     ["search", "x", "--system", "LOINC", "--limit", "0"],
                     ["search", "x", "--system", "LOINC", "--confirm", "-1"],
                     ["search", " ", "--system", "LOINC"]):
            with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
                self.run_cli(argv, [])
            self.assertEqual(cm.exception.code, 2, argv)


@unittest.skipUnless(
    os.environ.get("VSAC_API_KEY") and os.environ.get("VSAC_LIVE_TESTS") == "1",
    "set VSAC_API_KEY and VSAC_LIVE_TESTS=1 to hit UTS and VSAC",
)
class TestLiveSearch(unittest.TestCase):
    def test_search_asthma_control_test_in_loinc(self):
        c = vsac.VsacClient(use_cache=False)
        r = c.search("asthma control test", "LOINC", limit=20, confirm=5)
        self.assertEqual(r.status, "ok", r.message)
        by_code = {h.code: h for h in r.hits}
        self.assertIn("82674-3", by_code)
        hit = by_code["82674-3"]
        self.assertEqual(hit.system, "http://loinc.org")
        self.assertEqual(hit.vsac["status"], "ok")
        self.assertIn("Asthma Control Test", hit.vsac["display"])
        self.assertFalse(any(h.code.startswith("MTHU") for h in r.hits))
        self.assertNotIn(os.environ["VSAC_API_KEY"], repr(r))

    def test_search_no_match_is_not_found(self):
        r = vsac.VsacClient(use_cache=False).search("xyzzyqqzzy", "LOINC")
        self.assertEqual((r.status, r.hits), ("not-found", []))


@unittest.skipUnless(os.environ.get("VSAC_LIVE_TESTS") == "1", "set VSAC_LIVE_TESTS=1 to hit VSAC")
class TestLiveSmoke(unittest.TestCase):
    def setUp(self):
        self.c = vsac.VsacClient(use_cache=False)

    def test_lookup_copd(self):
        r = self.c.lookup_code(SNOMED, "13645005")
        self.assertEqual((r.status, r.exists), ("ok", True))

    def test_lookup_missing_code(self):
        self.assertEqual(self.c.lookup_code(SNOMED, "99999999").status, "not-found")

    def test_value_set_expand_and_check(self):
        oid = "2.16.840.1.113883.3.526.3.1240"
        self.assertEqual(self.c.value_set(oid).status, "ok")
        ex = self.c.expand(oid)
        self.assertEqual(ex.status, "ok")
        self.assertEqual(ex.total, len(ex.codes))
        first = ex.codes[0]
        self.assertTrue(self.c.in_value_set(oid, first.system, first.code).member)

    def test_code_systems(self):
        r = self.c.code_systems()
        self.assertEqual(r.status, "ok")
        self.assertIn("http://snomed.info/sct", [x.url for x in r.code_systems])


if __name__ == "__main__":
    unittest.main()
