"""VSAC (NLM Value Set Authority Center) FHIR client for the terminology criterion (C1).

See docs/adr/0006-vsac-access.md. Key points:

* Auth is HTTP Basic, username ``apikey``, password = env ``VSAC_API_KEY``. The key is
  never logged, cached, or placed in an error message.
* Every result carries ``status``: ``ok``, ``not-found`` or ``unavailable``. A failed
  call (network error, timeout, 5xx, auth failure, missing key) is ``unavailable`` and
  must never be treated as "not found".
* Successful (HTTP 200) responses are cached under ``.cache/vsac/`` keyed by request URL.

CLI (JSON on stdout; exit 0 ok, 1 not-found, 2 unavailable)::

    uv run python scripts/vsac.py [--no-cache] codesystems
    uv run python scripts/vsac.py lookup SYSTEM CODE
    uv run python scripts/vsac.py valueset OID
    uv run python scripts/vsac.py expand OID
    uv run python scripts/vsac.py check OID SYSTEM CODE
    uv run python scripts/vsac.py valuesets-for-code CODE [--library ID]
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import hashlib
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

OK = "ok"
NOT_FOUND = "not-found"
UNAVAILABLE = "unavailable"

DEFAULT_BASE = "https://cts.nlm.nih.gov/fhir"
DEFAULT_TIMEOUT = 30.0
MAX_TRIES = 3
PAGE_SIZE = 100  # VSAC caps CodeSystem/ValueSet searches at 100 per page
EXPAND_PAGE = 1000
MAX_PAGES = 500
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "vsac"

_sleep = time.sleep  # patched in tests


# ---------------------------------------------------------------- result types
@dataclasses.dataclass
class CodeSystem:
    name: str
    url: str
    version: str | None = None


@dataclasses.dataclass
class CodeSystemsResult:
    status: str
    message: str = ""
    code_systems: list[CodeSystem] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class LookupResult:
    status: str
    message: str = ""
    system: str = ""
    code: str = ""
    exists: bool | None = None
    display: str | None = None
    code_status: str | None = None  # "active"/"inactive" when VSAC reports it
    version: str | None = None


@dataclasses.dataclass
class ValueSetResult:
    status: str
    message: str = ""
    oid: str = ""
    name: str | None = None
    title: str | None = None
    version: str | None = None
    value_set_status: str | None = None
    steward: str | None = None  # ValueSet.publisher, else author extension


@dataclasses.dataclass
class ExpandedCode:
    system: str
    code: str
    display: str | None = None


@dataclasses.dataclass
class ExpandResult:
    status: str
    message: str = ""
    oid: str = ""
    total: int | None = None
    codes: list[ExpandedCode] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class CheckResult:
    status: str
    message: str = ""
    oid: str = ""
    system: str = ""
    code: str = ""
    member: bool | None = None  # None unless status == ok
    display: str | None = None


@dataclasses.dataclass
class ValueSetRef:
    oid: str
    name: str | None = None
    version: str | None = None
    steward: str | None = None


@dataclasses.dataclass
class ValueSetsForCodeResult:
    status: str
    message: str = ""
    code: str = ""
    library: str | None = None
    total: int | None = None
    value_sets: list[ValueSetRef] = dataclasses.field(default_factory=list)


# ---------------------------------------------------------------------- client
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects, so credentials cannot be replayed to another host."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class VsacClient:
    def __init__(
        self,
        base: str | None = None,
        api_key: str | None = None,
        cache_dir: Path | str | None = DEFAULT_CACHE_DIR,
        use_cache: bool = True,
        timeout: float = DEFAULT_TIMEOUT,
        opener: Any = None,
    ) -> None:
        self.base = (base or os.environ.get("VSAC_FHIR_BASE") or DEFAULT_BASE).rstrip("/")
        self._key = api_key if api_key is not None else os.environ.get("VSAC_API_KEY", "")
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.use_cache = use_cache and self.cache_dir is not None
        self.timeout = timeout
        self._opener = opener or urllib.request.build_opener(_NoRedirect)

    # -- low level
    def _scrub(self, text: str) -> str:
        if self._key:
            text = text.replace(self._key, "***")
            text = text.replace(base64.b64encode(f"apikey:{self._key}".encode()).decode(), "***")
        return text

    def _cache_path(self, url: str) -> Path:
        assert self.cache_dir is not None
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _get(self, path: str, params: dict[str, str] | None = None) -> tuple[str, Any, str]:
        """GET a FHIR resource. Returns (status, parsed JSON or None, message)."""
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params, safe=":/|")
        if not self._key:
            return UNAVAILABLE, None, "VSAC_API_KEY is not set; cannot query VSAC"

        if self.use_cache:
            cp = self._cache_path(url)
            try:
                return OK, json.loads(cp.read_text(encoding="utf-8"))["body"], "cached"
            except (OSError, ValueError, KeyError):
                pass

        token = base64.b64encode(f"apikey:{self._key}".encode()).decode()
        req = urllib.request.Request(
            url, headers={"Accept": "application/fhir+json", "Authorization": "Basic " + token}
        )
        last = "no attempt made"
        for attempt in range(1, MAX_TRIES + 1):
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    raw = resp.read()
                try:
                    body = json.loads(raw)
                except ValueError:
                    return UNAVAILABLE, None, "VSAC returned a non-JSON response"
                if self.use_cache:
                    self._write_cache(url, body)
                return OK, body, ""
            except urllib.error.HTTPError as e:
                code = e.code
                if code in (401, 403):
                    return UNAVAILABLE, None, (
                        f"VSAC authentication failed (HTTP {code}); check VSAC_API_KEY"
                    )
                if code == 404:
                    return NOT_FOUND, None, self._outcome_message(e) or "HTTP 404 not found"
                if code == 429 or code >= 500:
                    last = f"VSAC returned HTTP {code}"
                else:
                    return UNAVAILABLE, None, (
                        f"VSAC rejected the request (HTTP {code}): {self._outcome_message(e)}"
                    )
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
                last = f"network error: {type(e).__name__}"
            if attempt < MAX_TRIES:
                _sleep(2 ** (attempt - 1))
        return UNAVAILABLE, None, self._scrub(f"VSAC unavailable after {MAX_TRIES} tries ({last})")

    def _outcome_message(self, err: urllib.error.HTTPError) -> str:
        try:
            body = json.loads(err.read())
            issues = body.get("issue") or []
            msg = "; ".join(i.get("diagnostics", "") for i in issues if i.get("diagnostics"))
            if not msg:  # VSAC puts the detail in the generated narrative table
                import re

                div = body.get("text", {}).get("div", "")
                m = re.findall(r"<td>([^<]+)</td></tr></table>", div)
                msg = m[-1] if m else ""
            return self._scrub(msg)
        except Exception:
            return ""

    def _write_cache(self, url: str, body: Any) -> None:
        # Only the URL and response body are stored; never headers or the key.
        try:
            assert self.cache_dir is not None
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = self._cache_path(url).with_suffix(".tmp")
            tmp.write_text(json.dumps({"url": url, "body": body}), encoding="utf-8")
            tmp.replace(self._cache_path(url))
        except OSError:
            pass  # caching is best-effort

    # -- operations
    def code_systems(self) -> CodeSystemsResult:
        items: list[CodeSystem] = []
        offset = 0
        for _ in range(MAX_PAGES):
            st, body, msg = self._get(
                "/CodeSystem",
                {"_count": str(PAGE_SIZE), "_offset": str(offset), "_elements": "name,url,version"},
            )
            if st != OK:
                return CodeSystemsResult(st, msg)
            entries = body.get("entry") or []
            for e in entries:
                r = e.get("resource", {})
                items.append(CodeSystem(r.get("name", ""), r.get("url", ""), r.get("version")))
            offset += len(entries)
            if not entries or offset >= body.get("total", offset):
                break
        return CodeSystemsResult(OK, "", items)

    def lookup_code(self, system_url: str, code: str) -> LookupResult:
        out = LookupResult(UNAVAILABLE, system=system_url, code=code)
        st, body, msg = self._get("/CodeSystem/$lookup", {"system": system_url, "code": code})
        out.status, out.message = st, msg
        if st == NOT_FOUND:
            out.exists = False
        elif st == OK:
            vals = _params(body)
            out.exists = True
            out.display = vals.get("display")
            out.version = vals.get("version")
            out.code_status = "inactive" if vals.get("inactive") is True else (
                "active" if "inactive" in vals else None
            )
        return out

    def value_set(self, oid: str) -> ValueSetResult:
        out = ValueSetResult(UNAVAILABLE, oid=oid)
        st, body, msg = self._get("/ValueSet/" + urllib.parse.quote(oid, safe=""))
        out.status, out.message = st, msg
        if st == OK:
            out.name, out.title = body.get("name"), body.get("title")
            out.version, out.value_set_status = body.get("version"), body.get("status")
            out.steward = body.get("publisher") or _author(body)
        return out

    def expand(self, oid: str) -> ExpandResult:
        out = ExpandResult(UNAVAILABLE, oid=oid)
        path = "/ValueSet/" + urllib.parse.quote(oid, safe="") + "/$expand"
        offset = 0
        for _ in range(MAX_PAGES):
            st, body, msg = self._get(path, {"count": str(EXPAND_PAGE), "offset": str(offset)})
            if st != OK:
                out.status, out.message, out.codes = st, msg, []
                return out
            exp = body.get("expansion") or {}
            contains = exp.get("contains") or []
            out.total = exp.get("total", out.total)
            for c in contains:
                out.codes.append(ExpandedCode(c.get("system", ""), c.get("code", ""), c.get("display")))
            offset += len(contains)
            if not contains or out.total is None or offset >= out.total:
                break
        out.status = OK
        return out

    def in_value_set(self, oid: str, system_url: str, code: str) -> CheckResult:
        out = CheckResult(UNAVAILABLE, oid=oid, system=system_url, code=code)
        st, body, msg = self._get(
            "/ValueSet/" + urllib.parse.quote(oid, safe="") + "/$validate-code",
            {"system": system_url, "code": code},
        )
        out.status, out.message = st, msg
        if st == OK:
            vals = _params(body)
            out.member = vals.get("result") is True
            out.display = vals.get("display")
            if not out.member:
                out.message = vals.get("message", "")
        return out

    def value_sets_for_code(self, code: str, library: str | None = None) -> ValueSetsForCodeResult:
        """Reverse lookup: value sets whose expansion contains ``code`` (any system).

        ``library`` optionally restricts to an eCQM release, e.g. ``ecqm-update-2026-05-14``.
        """
        out = ValueSetsForCodeResult(UNAVAILABLE, code=code, library=library)
        offset = 0
        for _ in range(MAX_PAGES):
            params = {"code": code, "_count": str(PAGE_SIZE), "_offset": str(offset),
                      "_elements": "name,version,publisher"}
            if library:
                params["library"] = library
            st, body, msg = self._get("/ValueSet", params)
            if st != OK:
                out.status, out.message, out.value_sets = st, msg, []
                return out
            entries = body.get("entry") or []
            out.total = body.get("total", out.total)
            for e in entries:
                r = e.get("resource", {})
                out.value_sets.append(ValueSetRef(
                    str(r.get("id", "")).rsplit("-", 1)[0] if "-" in str(r.get("id", "")) else r.get("id", ""),
                    r.get("name"), r.get("version"), r.get("publisher")))
            offset += len(entries)
            if not entries or offset >= (out.total or 0):
                break
        out.status = OK
        return out


def _params(body: Any) -> dict[str, Any]:
    """Flatten a FHIR Parameters resource to {name: value}."""
    vals: dict[str, Any] = {}
    for p in (body or {}).get("parameter", []):
        for k, v in p.items():
            if k.startswith("value"):
                vals[p.get("name", "")] = v
    return vals


def _author(vs: dict[str, Any]) -> str | None:
    for ext in vs.get("extension", []):
        if ext.get("url", "").endswith("valueset-author"):
            return (ext.get("valueContactDetail") or {}).get("name")
    return None


# ------------------------------------------------- module-level convenience API
def _default(**kw: Any) -> VsacClient:
    return VsacClient(**kw)


def code_systems(client: VsacClient | None = None) -> CodeSystemsResult:
    return (client or _default()).code_systems()


def lookup_code(system_url: str, code: str, client: VsacClient | None = None) -> LookupResult:
    return (client or _default()).lookup_code(system_url, code)


def value_set(oid: str, client: VsacClient | None = None) -> ValueSetResult:
    return (client or _default()).value_set(oid)


def expand(oid: str, client: VsacClient | None = None) -> ExpandResult:
    return (client or _default()).expand(oid)


def in_value_set(oid: str, system_url: str, code: str, client: VsacClient | None = None) -> CheckResult:
    return (client or _default()).in_value_set(oid, system_url, code)


def value_sets_for_code(code: str, library: str | None = None,
                        client: VsacClient | None = None) -> ValueSetsForCodeResult:
    return (client or _default()).value_sets_for_code(code, library)


# ------------------------------------------------------------------------- CLI
_EXIT = {OK: 0, NOT_FOUND: 1, UNAVAILABLE: 2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Query the VSAC FHIR API (needs VSAC_API_KEY).")
    ap.add_argument("--no-cache", action="store_true", help="bypass the on-disk cache")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("codesystems")
    p = sub.add_parser("lookup"); p.add_argument("system"); p.add_argument("code")
    p = sub.add_parser("valueset"); p.add_argument("oid")
    p = sub.add_parser("expand"); p.add_argument("oid")
    p = sub.add_parser("check"); p.add_argument("oid"); p.add_argument("system"); p.add_argument("code")
    p = sub.add_parser("valuesets-for-code"); p.add_argument("code"); p.add_argument("--library")
    a = ap.parse_args(argv)

    client = VsacClient(use_cache=not a.no_cache)
    if a.cmd == "codesystems":
        res: Any = client.code_systems()
    elif a.cmd == "lookup":
        res = client.lookup_code(a.system, a.code)
    elif a.cmd == "valueset":
        res = client.value_set(a.oid)
    elif a.cmd == "expand":
        res = client.expand(a.oid)
    elif a.cmd == "check":
        res = client.in_value_set(a.oid, a.system, a.code)
    else:
        res = client.value_sets_for_code(a.code, a.library)
    print(json.dumps(dataclasses.asdict(res), indent=2))
    return _EXIT[res.status]


if __name__ == "__main__":
    sys.exit(main())
