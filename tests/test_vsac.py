import io
import json
import os
import socket
import sys
import tempfile
import unittest
import urllib.error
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
