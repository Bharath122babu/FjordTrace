"""Evidence-first company research. All production extraction is deterministic.

Uses only the Python standard library; live HTTP is isolated from fixture mode.
Sources are deliberately restricted instead of permitting generic search-result attribution.
"""
from __future__ import annotations

import concurrent.futures
import copy
import os
import datetime as dt
import gzip
import hashlib
import html
from html.parser import HTMLParser
import ipaddress
import json
import re
import socket
import sqlite3
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REG = "https://data.brreg.no/enhetsregisteret/api"
FIN = "https://data.brreg.no/regnskapsregisteret/regnskap"
STATES = ("available", "not_available", "blocked", "not_applicable", "ambiguous", "failed")
FAMILIES = ("legal_identity", "annual_accounts", "leadership", "workplaces", "website", "jobs", "public_activity")
UA = "FjordTrace/0.5 (Norwegian company research; local validation)"


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def normalized(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def valid_org(s: str) -> bool:
    if not isinstance(s, str) or not re.fullmatch(r"\d{9}", s):
        return False
    weights = (3, 2, 7, 6, 5, 4, 3, 2)
    check = 11 - (sum(int(a) * b for a, b in zip(s[:8], weights)) % 11)
    if check == 11:
        check = 0
    return check != 10 and check == int(s[-1])


def org_from(record: Any) -> str:
    if isinstance(record, (int, str)):
        return str(record).strip()
    if isinstance(record, dict):
        for key in ("organisasjonsnummer", "orgnr", "organisation_number", "organization_number", "company_number", "organizationNumber", "org_number"):
            if record.get(key) is not None:
                return str(record[key]).strip()
    return ""


def read_batch(path: Path) -> list[str]:
    """Handle official-style JSONL, array JSON, CSV, and plain text batches."""
    import csv
    data = path.read_text(encoding="utf-8-sig")
    if not data.strip():
        return []
    if path.suffix.lower() == ".csv":
        rows = list(csv.DictReader(data.splitlines()))
        if rows and any(org_from(r) for r in rows):
            return [org_from(r) for r in rows]
        return [row[0].strip() for row in csv.reader(data.splitlines()) if row]
    if data.lstrip().startswith("["):
        return [org_from(item) for item in json.loads(data)]
    if data.lstrip().startswith("{"):
        try:
            obj = json.loads(data)
            if isinstance(obj, dict):
                for key in ("companies", "organisations", "organizations", "org_numbers", "orgnrs", "organisation_numbers", "organization_numbers"):
                    if isinstance(obj.get(key), list):
                        return [org_from(item) for item in obj[key]]
        except json.JSONDecodeError:
            pass
    result = []
    for line in data.splitlines():
        if not line.strip():
            continue
        if line.lstrip().startswith("{") or line.lstrip().startswith('"'):
            result.append(org_from(json.loads(line)))
        else:
            result.append(line.strip())
    return result


class Budget:
    def __init__(self, max_requests: int = 2000, seconds: float = 2400):
        self.max_requests = max_requests
        self.started = time.monotonic()
        self.deadline = self.started + seconds
        self.lock = threading.Lock()
        self.count = 0
        self.unfetched_core = 0
        self.skipped_extras = 0
        self.family_counts: dict[str, int] = {}
        self.family_caps: dict[str, int] = {}

    def set_family_caps(self, caps: dict[str, int]):
        with self.lock:
            self.family_caps = caps.copy()

    def reserve_core(self, n: int) -> None:
        """Protect one entity lookup per uncached organisation from extra requests."""
        with self.lock:
            self.unfetched_core = max(0, n)

    def claim(self, primary: bool = False, kind: str = "other") -> bool:
        with self.lock:
            if primary and self.unfetched_core:
                self.unfetched_core -= 1
            if self.count >= self.max_requests or time.monotonic() >= self.deadline - 4:
                if not primary:
                    self.skipped_extras += 1
                return False
            family = "site" if kind in ("website", "robots", "feed") else kind
            if not primary and family in self.family_caps and self.family_counts.get(family, 0) >= self.family_caps[family]:
                self.skipped_extras += 1
                return False
            if not primary and self.count + self.unfetched_core >= self.max_requests:
                self.skipped_extras += 1
                return False
            self.count += 1
            self.family_counts[family] = self.family_counts.get(family, 0) + 1
            return True

    def remaining(self) -> float:
        return max(0, self.deadline - time.monotonic())


class NetworkError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass
class Response:
    url: str
    status: int
    body: bytes
    retrieved_at: str
    content_type: str = "application/json"
    upstream_body: bytes | None = None
    archive_metadata: dict | None = None


class GuardRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, reserve_redirect=None):
        self.reserve_redirect = reserve_redirect

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        old = urllib.parse.urlsplit(request.full_url)
        nxt = urllib.parse.urlsplit(newurl)
        # Only same host with https; no cross-host credential or DNS pivot.
        if nxt.scheme != "https" or nxt.hostname != old.hostname or nxt.port not in (None, 443):
            raise NetworkError("blocked", "Cross-host or non-HTTPS redirect refused")
        if self.reserve_redirect:
            self.reserve_redirect(newurl, getattr(request, "fjordtrace_org", "_redirect"),
                                  getattr(request, "fjordtrace_kind", "other"))
        redirected = super().redirect_request(request, fp, code, msg, headers, newurl)
        if redirected is not None:
            redirected.fjordtrace_org = getattr(request, "fjordtrace_org", "_redirect")
            redirected.fjordtrace_kind = getattr(request, "fjordtrace_kind", "other")
        return redirected


class Fetcher:
    def __init__(self, budget: Budget, fixtures: Path | None = None, timeout: float = 5.0):
        self.budget, self.fixtures, self.timeout = budget, fixtures, timeout
        self.usage: dict[str,int] = {}
        self.usage_lock = threading.Lock()
        self.rate_lock = threading.Lock()
        self.next_request_at = 0.0
        self.host_next_request_at = {}
        self.host_min_interval = 0.35
        self.prefetched: dict[str, Response] = {}
        self.prefetched_site_candidates: dict[str, dict] = {}
        self.prefetched_jobs: dict[str, list[Response]] = {}
        self.prefetched_roles: dict[str, Response] = {}
        self.roles_archive_report: dict | None = None
        self.prefetched_job_links: dict[str, Response] = {}
        self.nav_feed_report: dict | None = None
        self.bulk_error: str | None = None
        self.request_log: list[dict] = []
        self.history_next_at = 0.0
        self.opener = urllib.request.build_opener(GuardRedirect(self.reserve_redirect))
        self.opener.addheaders = [("User-Agent", UA), ("Accept", "application/json,text/html;q=0.8")]

    def reserve_redirect(self, url: str, org: str, kind: str):
        if not self.budget.claim(kind=kind):
            raise NetworkError("blocked", "Redirect request budget exhausted")
        with self.usage_lock:
            self.usage[org] = self.usage.get(org, 0) + 1
            self.request_log.append({"organisation_number": org, "kind": kind + "_redirect",
                "url": url, "started_at": utcnow(), "state": "redirect_reserved", "bytes": 0})

    def get(self, url: str, orgnr: str, kind: str, *, headers: dict[str, str] | None = None) -> Response:
        if self.fixtures is not None:
            ext = "html" if kind == "website" else "json"
            p = self.fixtures / orgnr / (kind + "." + ext)
            if not p.exists():
                raise NetworkError("not_available", f"Fixture missing: {kind}")
            body = p.read_bytes()
            return Response(url, 200, body, "2026-10-12T00:00:00+00:00", "text/html" if kind == "website" else "application/json")
        if kind == "entity" and orgnr in self.prefetched:
            return self.prefetched[orgnr]
        if kind == "roles" and orgnr in self.prefetched_roles:
            return self.prefetched_roles[orgnr]
        if not self.budget.claim(primary=kind in ("entity", "entity_batch"), kind=kind):
            raise NetworkError("blocked" if kind not in ("entity", "entity_batch") else "failed",
                               "Global request/time budget exhausted; source not checked")
        with self.usage_lock:
            self.usage[orgnr] = self.usage.get(orgnr, 0) + 1
            attempt = {"organisation_number": orgnr, "kind": kind, "url": url,
                       "started_at": utcnow(), "state": "attempted", "bytes": 0}
            self.request_log.append(attempt)
        parsed = urllib.parse.urlsplit(url)
        if headers and parsed.hostname != "pam-stilling-feed.nav.no":
            raise NetworkError("blocked", "Custom headers restricted to NAV")
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise NetworkError("blocked", "Unsafe URL")
        if parsed.hostname != "data.brreg.no":
            from .safe_transport import validate_url, safe_addresses, UnsafeDestination
            try:
                validate_url(url)
                safe_addresses(parsed.hostname or "")
            except UnsafeDestination as exc:
                raise NetworkError("blocked", str(exc)) from exc
        source_timeout = max(self.timeout, 30.0) if kind == "nav_index" else self.timeout
        timeout = max(0.5, min(source_timeout, self.budget.remaining() - 1))
        if self.budget.remaining() <= 2:
            raise NetworkError("failed", "Deadline reached")
        try:
            # Gentle global pacing, including when many companies are in flight.
            with self.rate_lock:
                delay = self.next_request_at - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
                host = parsed.hostname or ""
                host_delay = self.host_next_request_at.get(host, 0) - time.monotonic()
                if host_delay > 0:
                    time.sleep(host_delay)
                if kind in ("filing_years", "account_pdf"):
                    history_delay = self.history_next_at - time.monotonic()
                    if history_delay > 0:
                        time.sleep(min(history_delay, self.budget.remaining()))
                    self.history_next_at = time.monotonic() + 2.1
                self.next_request_at = time.monotonic() + 0.04
                self.host_next_request_at[host] = time.monotonic() + self.host_min_interval
            timeout = min(source_timeout, self.budget.remaining() - 1)
            if timeout <= 0:
                raise NetworkError("failed", "Deadline reached during pacing")
            size_limit = 2_000_000 if kind == "website" else 850_000 if kind in ("robots", "feed") else 3_000_000
            user_agent = os.environ.get("FJORDTRACE_USER_AGENT", UA)
            if parsed.hostname != "data.brreg.no":
                from .safe_transport import fetch as safe_fetch, UnsafeDestination
                try:
                    final_url, status, body, content_type = safe_fetch(url, timeout=timeout,
                        max_bytes=size_limit, user_agent=user_agent,
                        reserve_redirect=lambda target: self.reserve_redirect(target, orgnr, kind),
                        **({"headers": headers} if headers else {}))
                except UnsafeDestination as exc:
                    failure = NetworkError("blocked", str(exc))
                    if hasattr(exc, "url"):
                        failure.redirect_candidate = exc.url
                    raise failure from exc
                if status == 404:
                    raise NetworkError("not_available", "HTTP 404")
                if status in (401, 403, 410, 429):
                    raise NetworkError("blocked", f"HTTP {status}")
                if status >= 400:
                    raise NetworkError("failed", f"HTTP {status}")
                attempt.update(state="available", status=status, bytes=len(body), completed_at=utcnow())
                return Response(final_url, status, body, utcnow(), content_type)
            req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "application/json,text/html;q=0.8"})
            req.fjordtrace_org, req.fjordtrace_kind = orgnr, kind
            with self.opener.open(req, timeout=timeout) as res:
                body = res.read(size_limit + 1)
                if len(body) > size_limit:
                    raise NetworkError("blocked", "Response body too large")
                attempt.update(state="available", status=res.status, bytes=len(body), completed_at=utcnow())
                return Response(res.url, res.status, body, utcnow(), res.headers.get_content_type())
        except urllib.error.HTTPError as e:
            attempt.update(state="http_error", status=e.code, completed_at=utcnow())
            if e.code == 404:
                raise NetworkError("not_available", f"HTTP {e.code}")
            if e.code in (401, 403, 410, 429):
                raise NetworkError("blocked", f"HTTP {e.code}")
            raise NetworkError("failed", f"HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as e:
            attempt.update(state="failed", error=type(e).__name__, completed_at=utcnow())
            raise NetworkError("failed", f"Network unavailable: {type(e).__name__}")
        except NetworkError as e:
            attempt.update(state=e.kind, error=str(e), completed_at=utcnow())
            raise

    @staticmethod
    def _validate_public_host(host: str) -> None:
        if not host or host.lower() in ("localhost",) or host.endswith(".local"):
            raise NetworkError("blocked", "Local hostname refused")
        try:
            resolved = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            if not resolved or any(not ipaddress.ip_address(item[4][0]).is_global for item in resolved):
                raise NetworkError("blocked", "Host resolved to non-public IP")
        except socket.gaierror:
            raise NetworkError("failed", "Unable to resolve website host")


def prefetch_registry(fetcher: Fetcher, orgs: list[str], chunk_size: int = 100) -> dict[str, Response]:
    """Use supported multi-organisation BRREG search, with fail-closed fallback.

    Source snapshots hold the exact canonical entity object retrieved from the query,
    while url documents the *actual* batch query (not a fabricated per-entity GET).
    """
    if fetcher.fixtures is not None:
        return {}
    targets = [o for o in dict.fromkeys(orgs) if valid_org(o) and o not in fetcher.prefetched]
    if not targets:
        return {}
    for start in range(0, len(targets), max(1, min(chunk_size, 500))):
        chunk = targets[start:start + max(1, min(chunk_size, 500))]
        url = REG + "/enheter?" + urllib.parse.urlencode({"organisasjonsnummer": ",".join(chunk), "size": len(chunk)})
        try:
            resp = fetcher.get(url, "_registry_batch", "entity_batch")
            data = json.loads(resp.body)
            rows = data.get("_embedded", {}).get("enheter", [])
            if not isinstance(rows, list):
                raise ValueError("Registry batch response missing embedded enheter list")
            if data.get("page", {}).get("totalPages", 1) > 1:
                raise ValueError("Registry batch response was paginated/incomplete")
            requested = set(chunk)
            unique = {}
            for row in rows:
                if not isinstance(row, dict):
                    continue
                org = str(row.get("organisasjonsnummer", ""))
                if org not in requested or org in unique:
                    raise ValueError("Duplicate/unrequested entity in official batch")
                unique[org] = row
            for org, row in unique.items():
                # Snapshot is exact per-entity object, derived exclusively from a named API result.
                raw = normalized(row).encode("utf-8")
                fetcher.prefetched[org] = Response(resp.url, resp.status, raw, resp.retrieved_at,
                                                  upstream_body=resp.body)
        except (NetworkError, TypeError, ValueError, KeyError) as e:
            fetcher.bulk_error = type(e).__name__ + ": " + str(e)[:100]
            # Individual entity lookups remain available, so no false empty results.
    return fetcher.prefetched


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.feed_links: list[str] = []
        self.scripts: list[str] = []
        self._script = False
        self._hidden = 0
        self._script_parts: list[str] = []
        self._href: str | None = None
        self._linktext = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        d = dict(attrs)
        if tag in ("script", "style", "template", "noscript"):
            self._hidden += 1
        if (tag == "link" and d.get("href") and d.get("type", "").lower() in
                ("application/rss+xml", "application/atom+xml") and "alternate" in d.get("rel", "").lower()):
            self.feed_links.append(d["href"])
        if tag == "script" and d.get("type") == "application/ld+json":
            self._script = True
            self._script_parts = []
        if tag == "a" and d.get("href"):
            self._href, self._linktext = d["href"], ""

    def handle_data(self, data: str):
        if self._script:
            self._script_parts.append(data)
        elif not self._hidden and data.strip():
            self.parts.append(data)
        if self._href:
            self._linktext += data

    def handle_endtag(self, tag: str):
        if tag == "script":
            if self._script:
                self.scripts.append("".join(self._script_parts))
            self._script = False
        if tag in ("script", "style", "template", "noscript"):
            self._hidden = max(0, self._hidden - 1)
        if tag == "a" and self._href:
            self.links.append((self._href, self._linktext.strip()))
            self._href = None

    def jsonld(self) -> list[dict]:
        out: list[dict] = []
        for s in self.scripts:
            try:
                obj = json.loads(s)
                if isinstance(obj, dict):
                    obj = obj.get("@graph", [obj])
                if isinstance(obj, list):
                    out.extend(x for x in obj if isinstance(x, dict))
            except (ValueError, TypeError):
                continue
        return out


def make_claim(field: str, key: str, val: Any, evidence: dict, selector: str, period: str | None = None) -> dict:
    return {"field": field, "key": key, "value": val, "source_url": evidence["url"], "retrieved_at": evidence["retrieved_at"],
            "snapshot_id": evidence["snapshot_id"], "content_sha256": evidence["content_sha256"],
            "selector": selector, "reporting_period": period, "identity_verified": True}


def fmt_address(v: Any) -> str | None:
    if not isinstance(v, dict):
        return None
    parts = v.get("adresse") or []
    if isinstance(parts, str):
        parts = [parts]
    ans = ", ".join(str(x) for x in [*parts, v.get("postnummer"), v.get("poststed"), v.get("landkode")] if x)
    return ans or None


def company_envelope(org: str) -> dict:
    return {"organization_number": org, "status": "not_available", "legal_identity": None,
            "annual_accounts": {"latest_filing_year": None, "figures": None, "history": []},
            "leadership": [], "workplaces": [], "website": None, "website_identity": "not_available", "jobs": [], "public_activity": [],
            "claims": [], "evidence": [], "relationships": [], "source_snapshots": [], "observed_fields": [], "financials_observed": False,
            "availability": {key: "not_available" for key in FAMILIES},
            "refresh": {"checked_at": utcnow(), "changes": [], "prior_evidence_preserved": True},
            "summary": "No verified company information available.", "errors": [], "request_count": 0}


class Agent:
    def __init__(self, fetcher: Fetcher, crawl_web: bool = False, fetch_roles: bool = True, fetch_financials: bool = False, fetch_subunits: bool = False,
                 site_pages: int = 4, filing_years: bool = False, fetch_groups: bool = False,
                 domain_candidates: bool = False):
        self.fetcher, self.crawl_web, self.fetch_roles, self.fetch_financials, self.fetch_subunits = fetcher, crawl_web, fetch_roles, fetch_financials, fetch_subunits
        self.site_pages = site_pages
        self.filing_years = filing_years
        self.fetch_groups = fetch_groups
        self.domain_candidates = domain_candidates

    def research(self, org: str) -> tuple[dict, list[tuple[str, bytes]]]:
        result = company_envelope(org)
        raw_snapshots: list[tuple[str, bytes]] = []
        if not valid_org(org):
            result["status"] = "failed"
            result["errors"].append({"source": "input", "state": "failed", "message": "Invalid 9-digit Norwegian organisation-number checksum"})
            return result, raw_snapshots
        def get(kind: str, url: str) -> tuple[Any, dict] | None:
            try:
                response = self.fetcher.get(url, org, kind)
                if kind in ("website", "feed"):
                    data: Any = response.body.decode("utf-8", "replace")
                    allowed_types = ("text/html", "application/xhtml+xml", "text/plain") if kind == "website" else ("application/rss+xml", "application/atom+xml", "application/xml", "text/xml", "text/plain")
                    if response.content_type not in allowed_types:
                        raise ValueError("Unsupported website/feed response content type")
                else:
                    data = json.loads(response.body)
                sid = digest((org + response.url + "\n").encode() + response.body)
                ev = {"snapshot_id": sid, "url": response.url, "requested_url": url,
                      "retrieved_at": response.retrieved_at, "content_sha256": digest(response.body),
                      "source_type": "company_website" if kind in ("website", "feed") else "candidate_discovery" if kind == "wikidata_batch" else "official_register",
                      "http_status": response.status, "extraction_method": "official_batch_projection_v2" if kind == "entity" and org in self.fetcher.prefetched else "deterministic_v2"}
                if response.archive_metadata:
                    ev.update(response.archive_metadata, extraction_method="official_roles_archive_row_v1")
                if response.upstream_body is not None:
                    upstream_sid = digest((org + response.url + "\n").encode() + response.upstream_body)
                    result["source_snapshots"].append({**ev, "snapshot_id": upstream_sid,
                        "content_sha256": digest(response.upstream_body),
                        "extraction_method": "raw_official_batch_response"})
                    raw_snapshots.append((upstream_sid, response.upstream_body))
                    ev["derived_from_snapshot"] = upstream_sid
                    ev["source_row_key"] = org
                existing = next((x for x in result['source_snapshots'] if x['snapshot_id'] == sid), None)
                if existing:
                    # Two requested paths may resolve to the identical immutable
                    # URL/body. Reuse its metadata so every citation stays aligned.
                    ev = existing
                else:
                    result["source_snapshots"].append(ev)
                    raw_snapshots.append((sid, response.body))
                return data, ev
            except NetworkError as e:
                result["errors"].append({"source": kind, "state": e.kind, "message": str(e)})
                if hasattr(e, "redirect_candidate"):
                    result["errors"][-1]["redirect_candidate"] = e.redirect_candidate
                family = {"entity": "legal_identity", "roles": "leadership", "finance": "annual_accounts", "website": "website", "subunits": "workplaces"}.get(kind)
                if family and result["availability"][family] not in ("available", "ambiguous"):
                    result["availability"][family] = e.kind
                return None
            except (UnicodeDecodeError, ValueError, TypeError) as e:
                result["errors"].append({"source": kind, "state": "failed", "message": "Invalid source payload"})
                return None

        item = get("entity", f"{REG}/enheter/{org}")
        if item is None:
            result["status"] = result["availability"]["legal_identity"]
            # A transport-level 410 alone is not a verified legal erasure request.
            return result, raw_snapshots
        entity, ev = item
        if not isinstance(entity, dict) or str(entity.get("organisasjonsnummer", "")) != org:
            result["status"] = "ambiguous"
            result["availability"]["legal_identity"] = "ambiguous"
            result["errors"].append({"source": "entity", "state": "ambiguous", "message": "Official response organisation number mismatch"})
            result["source_snapshots"].clear()
            return result, []
        add = result["claims"].append

        def claim(field, key, val, evidence, selector, period=None):
            if val is not None and val != "":
                add(make_claim(field, key, val, evidence, selector, period))

        legal = {"name": entity.get("navn"), "legal_form": (entity.get("organisasjonsform") or {}).get("kode"),
                 "registered_address": fmt_address(entity.get("forretningsadresse")),
                 "industry": (entity.get("naeringskode1") or {}).get("beskrivelse"),
                 "activity": entity.get("aktivitet") or entity.get("vedtektsfestetFormaal"),
                 "employees": entity.get("antallAnsatte"), "registered_date": entity.get("registreringsdatoEnhetsregisteret")}
        result["legal_identity"] = legal
        selectors = {"name": "$.navn", "legal_form": "$.organisasjonsform.kode", "registered_address": "$.forretningsadresse", "industry": "$.naeringskode1.beskrivelse", "activity": "$.aktivitet", "employees": "$.antallAnsatte", "registered_date": "$.registreringsdatoEnhetsregisteret"}
        if not entity.get("aktivitet"):
            selectors["activity"] = "$.vedtektsfestetFormaal"
        for key, val in legal.items():
            claim("legal_identity", key, val, ev, selectors[key])
        result["availability"]["legal_identity"] = "available"
        result["observed_fields"].extend(["legal_identity", "workplaces", "annual_accounts"])
        result["status"] = "available"
        yr = entity.get("sisteInnsendteAarsregnskap")
        if isinstance(yr, (str, int)) and re.fullmatch(r"(?:19|20)\d\d", str(yr)):
            yr = int(yr)
            result["annual_accounts"]["latest_filing_year"] = yr
            claim("annual_accounts", "latest_filing_year", yr, ev, "$.sisteInnsendteAarsregnskap", str(yr))
            result["availability"]["annual_accounts"] = "available"  # filing date only, not actual amounts
        if self.fetch_roles:
            rr = get("roles", f"{REG}/enheter/{org}/roller")
            if rr:
                roles, revid = rr
                if isinstance(roles, dict) and str(roles.get("organisasjonsnummer", org)) == org:
                    result["observed_fields"].append("leadership")
                    for gi, group in enumerate(roles.get("rollegrupper", [])):
                        for ri, role in enumerate(group.get("roller", [])):
                            if role.get("avregistrert") or (role.get("person") or {}).get("erDoed"):
                                continue
                            role_type = role.get("type") or {}
                            person = role.get("person") or {}
                            name_val = person.get("navn") or {}
                            if isinstance(name_val, dict):
                                fullname = " ".join(str(name_val.get(k, "")).strip() for k in ("fornavn", "mellomnavn", "etternavn")).strip()
                            else:
                                fullname = str(name_val).strip() if name_val else ""
                            if not fullname:
                                unit = role.get("enhet") or {}
                                fullname = str(unit.get("navn", "")).strip()
                            if not fullname:
                                continue
                            relation = {"name": fullname, "role": role_type.get("beskrivelse") or role_type.get("kode"), "role_code": role_type.get("kode")}
                            result["leadership"].append(relation)
                            claim("leadership", f"role:{role_type.get('kode','unknown')}:{fullname}", relation, revid, f"$.rollegrupper[{gi}].roller[{ri}]")
                    result["availability"]["leadership"] = "available" if result["leadership"] else "not_available"
        if legal["registered_address"]:
            result["workplaces"].append({"kind": "registered_address", "address": legal["registered_address"]})
            claim("workplaces", "registered_address", legal["registered_address"], ev, "$.forretningsadresse")
            result["availability"]["workplaces"] = "available"
        if self.fetch_subunits:
            self._subunits(org, get, result, claim)
        if self.fetch_groups:
            from .relations import exact_group_edges
            group = get("group", f"{REG}/konsernstruktur/{org}")
            if group:
                try:
                    edges = exact_group_edges(group[0], org)
                    for edge, selector in edges:
                        result["relationships"].append(edge)
                        claim("relationships", "subsidiary:" + edge["child_orgnr"], edge, group[1], selector, edge.get("effective_date"))
                    result["observed_fields"].append("relationships")
                except ValueError as exc:
                    result["errors"].append({"source": "group", "state": "ambiguous", "message": str(exc)})
        homepage = entity.get("hjemmeside")
        website_candidate = self.fetcher.prefetched_site_candidates.get(org)
        if not website_candidate and self.domain_candidates and self.crawl_web:
            from .coverage import legal_name_domain_candidate
            website_candidate = legal_name_domain_candidate(entity.get('navn'))
        if (not isinstance(homepage, str) or not homepage.strip()) and website_candidate:
            homepage = website_candidate["url"]
            result["website_candidate"] = website_candidate
        if isinstance(homepage, str) and homepage.strip():
            domain = homepage.strip()
            if domain.startswith("http://"):
                domain = "https://" + domain[7:]
            elif not domain.startswith("https://"):
                domain = "https://" + domain
            u = urllib.parse.urlsplit(domain)
            if u.scheme == "https" and u.hostname and u.port in (None, 443) and not u.username and not u.password:
                if website_candidate and not entity.get("hjemmeside"):
                    result["website_identity"] = {
                        'legal_name_domain_hypothesis':'domain_hypothesis_unverified_candidate',
                        'nav_exact_employer_homepage_candidate':'nav_employer_unverified_candidate'
                    }.get(website_candidate.get('discovery_method'),'wikidata_unverified_candidate')
                    result["availability"]["website"] = "ambiguous"
                else:
                    result["website"] = domain
                    result["website_identity"] = "registry_declared_candidate"
                    result["availability"]["website"] = "ambiguous"
                    # This means the legal register lists the URL; it does NOT prove
                    # independent site ownership or brand relationship.
                    claim("website", "registry_declared_website", domain, ev, "$.hjemmeside")
                if self.crawl_web:
                    self._crawl_site(org, domain, get, result, claim)
            else:
                result["availability"]["website"] = "ambiguous"
        if self.fetch_financials:
            self._finance(org, get, result, claim)
        if self.filing_years:
            self._filing_years(org, get, result, claim)
        if self.fetcher.nav_feed_report is not None:
            from .nav_jobs import extract_job, source_evidence
            result["job_source_coverage"] = self.fetcher.nav_feed_report
            for response in self.fetcher.prefetched_jobs.get(org, []):
                obj = json.loads(response.body)
                link = self.fetcher.prefetched_job_links.get(obj.get("uuid"))
                job = extract_job(obj, org, subunit=json.loads(link.body) if link else None)
                if job is None:
                    continue
                evidence = source_evidence(response, org)
                result["source_snapshots"].append(evidence)
                raw_snapshots.append((evidence["snapshot_id"], response.body))
                result["jobs"].append(job)
                linked_evidence = None
                if link:
                    linked_evidence = source_evidence(link, org)
                    linked_evidence.update(source_type="official_register", extraction_method="official_subunit_parent_v1")
                    if not any(ev["snapshot_id"] == linked_evidence["snapshot_id"] for ev in result["source_snapshots"]):
                        result["source_snapshots"].append(linked_evidence)
                        raw_snapshots.append((linked_evidence["snapshot_id"], link.body))
                path = "$.ad_content.title" if "ad_content" in json.loads(response.body) else "$.json.title"
                claim("jobs", "nav_job:" + job["id"], job, evidence, path, job["posted"])
                if linked_evidence:
                    result["claims"][-1]["identity_evidence_ids"] = [linked_evidence["snapshot_id"]]
            if result["jobs"]:
                result["availability"]["jobs"] = "available"
            elif result["availability"]["jobs"] != "available":
                result["availability"]["jobs"] = "blocked"
        name = legal["name"] or org
        segments = [f"{name} is registered under Norwegian organisation number {org}."]
        if legal["industry"]:
            segments.append("Registered industry: " + legal["industry"] + ".")
        if legal["registered_address"]:
            segments.append("Registered address: " + legal["registered_address"] + ".")
        if yr:
            segments.append(f"Latest reported annual-account filing year in the legal register: {yr}; this does not verify numeric results.")
        if result["annual_accounts"]["figures"]:
            segments.append("Numerical accounts are separately attributed to an exact-entity filing and reporting period.")
        unknown = [s for s in ("financial results", "jobs", "public activity", "verified company website") if
                   (s == "financial results" and not result["annual_accounts"]["figures"]) or
                   (s == "jobs" and not result["jobs"]) or
                   (s == "public activity" and not result["public_activity"]) or
                   (s == "verified company website" and result["website_identity"] != "exact_org_number_visible")]
        if unknown:
            segments.append("Not established: " + ", ".join(unknown) + ".")
        result["summary"] = " ".join(segments)
        result["evidence"] = result["source_snapshots"]  # immutable snapshot pointers
        result["request_count"] = self.fetcher.usage.get(org, 0)
        return result, raw_snapshots

    def _subunits(self, org, get, out, claim):
        url = REG + "/underenheter?" + urllib.parse.urlencode({"overordnetEnhet": org, "size": 100})
        rr = get("subunits", url)
        if not rr:
            return
        response, ev = rr
        if not isinstance(response, dict):
            out["availability"]["workplaces"] = "ambiguous"
            return
        children = response.get("_embedded", {}).get("underenheter", [])
        if not isinstance(children, list):
            out["errors"].append({"source": "subunits", "state": "ambiguous", "message": "Malformed official subunit response"})
            return
        seen = set()
        for i, child in enumerate(children):
            if not isinstance(child, dict) or str(child.get("overordnetEnhet", "")) != org:
                out["errors"].append({"source": "subunits", "state": "ambiguous", "message": "Unrelated/malformed subunit withheld"})
                continue
            unitno = str(child.get("organisasjonsnummer", ""))
            if not valid_org(unitno) or unitno in seen:
                continue
            seen.add(unitno)
            address = fmt_address(child.get("beliggenhetsadresse"))
            if not address:
                continue
            workplace = {"kind": "registered_subunit", "subunit_orgnr": unitno, "name": child.get("navn"), "address": address}
            out["workplaces"].append(workplace)
            claim("workplaces", "subunit:" + unitno, workplace, ev, f"$._embedded.underenheter[{i}].beliggenhetsadresse")
            out["availability"]["workplaces"] = "available"
        if response.get("page", {}).get("totalPages", 1) > 1:
            out["errors"].append({"source": "subunits", "state": "ambiguous", "message": "Subunit list partial; additional pages not fetched"})
            # Avoid falsely retiring previously observed subunits on a partial listing.
            out["observed_fields"] = [k for k in out["observed_fields"] if k != "workplaces"]
        elif not any(e.get("source") == "subunits" and e.get("state") == "ambiguous" for e in out["errors"]):
            out["subunits_complete"] = True

    def _finance(self, org, get, out, claim):
        url = f"{FIN}/{org}"
        rr = get("finance", url)
        if not rr:
            return
        accounts, ev = rr
        if isinstance(accounts, dict):
            if isinstance(accounts.get("_embedded"), dict):
                accounts = next((v for v in accounts["_embedded"].values() if isinstance(v, list)), [])
            elif isinstance(accounts.get("content"), list):
                accounts = accounts["content"]
            else:
                accounts = [accounts]
        if not isinstance(accounts, list):
            out["availability"]["annual_accounts"] = "ambiguous"
            return
        matching = []
        for index, account in enumerate(accounts):
            if not isinstance(account, dict):
                continue
            ident = ((account.get("virksomhet") or {}).get("organisasjonsnummer"))
            period = (account.get("regnskapsperiode") or {}).get("tilDato")
            try:
                parsed_period = dt.date.fromisoformat(period) if isinstance(period, str) else None
            except ValueError:
                parsed_period = None
            if (str(ident or "") == org and parsed_period and parsed_period <= dt.datetime.now(dt.timezone.utc).date()
                    and account.get("regnskapstype") in (None, "SELSKAP")):
                matching.append((index, account))
        if not matching:
            out["availability"]["annual_accounts"] = "ambiguous"
            out["errors"].append({"source": "finance", "state": "ambiguous", "message": "No exact-entity accounts with dated reporting period"})
            return
        out["financials_observed"] = False
        conflicts_found = False
        # Every path below is checked against BRREG's published regnskapsregister API
        # schema. Do not guess alternative paths or substitute zero for absence.
        mapping = {
            "revenue": ("resultatregnskapResultat", "driftsresultat", "driftsinntekter", "sumDriftsinntekter"),
            "sales_revenue": ("resultatregnskapResultat", "driftsresultat", "driftsinntekter", "salgsinntekter"),
            "operating_profit": ("resultatregnskapResultat", "driftsresultat", "driftsresultat"),
            "net_profit": ("resultatregnskapResultat", "aarsresultat"),
            "profit_before_tax": ("resultatregnskapResultat", "ordinaertResultatFoerSkattekostnad"),
            "operating_expenses": ("resultatregnskapResultat", "driftsresultat", "driftskostnad", "sumDriftskostnad"),
            "wage_costs": ("resultatregnskapResultat", "driftsresultat", "driftskostnad", "loennskostnad"),
            "net_finance": ("resultatregnskapResultat", "finansresultat", "nettoFinans"),
            "assets": ("eiendeler", "sumEiendeler"),
            "equity_and_liabilities": ("egenkapitalGjeld", "sumEgenkapitalGjeld"),
        }
        # Revised filings can disagree for the same period. Do not silently pick
        # an arbitrary version when the source lacks a trusted revision order.
        periods = {}
        for index, candidate in matching:
            periods.setdefault(candidate["regnskapsperiode"]["tilDato"], []).append((index, candidate))
        safe_accounts = []
        for period, filings in periods.items():
            values = {normalized({k: f.get(k) for k in ("resultatregnskapResultat", "eiendeler", "egenkapitalGjeld", "valuta")}) for _, f in filings}
            if len(values) > 1:
                conflicts_found = True
                out["errors"].append({"source": "finance", "state": "ambiguous",
                                      "message": f"Conflicting annual-account submissions for period {period}; no figures published for that period"})
            else:
                safe_accounts.append(filings[0])
        complete_history = []
        for index, account in sorted(safe_accounts, key=lambda a: a[1]["regnskapsperiode"]["tilDato"], reverse=True):
            period = account["regnskapsperiode"]["tilDato"]
            currency = account.get("valuta")
            if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
                currency = None
            figures = {}
            for key, path in mapping.items():
                value = account
                for part in path:
                    value = value.get(part) if isinstance(value, dict) else None
                if type(value) in (int, float) and __import__("math").isfinite(value) and abs(value) < 10**18:
                    figures[key] = {"amount": value, "currency": currency,
                                    "period_end": period, "period_start": account.get("regnskapsperiode", {}).get("fraDato"),
                                    "account_type": account.get("regnskapstype") or "unspecified",
                                    "unit": "as_reported"}
                    locator = f"$[{index}]" if isinstance(rr[0], list) else "$"
                    claim("annual_accounts", f"financial:{period}:{key}", figures[key], ev, locator + "." + ".".join(path), period)
            if figures:
                complete_history.append({"period_end": period, "figures": figures})
        if complete_history:
            out["financials_observed"] = not conflicts_found
            out["annual_accounts"]["history"] = complete_history
            out["annual_accounts"]["figures"] = complete_history[0]["figures"]
            out["availability"]["annual_accounts"] = "available"

    def _filing_years(self, org, get, out, claim):
        """Years with BRREG annual-account PDF copies; does NOT infer amounts."""
        url = f"{FIN}/aarsregnskap/kopi/{org}/aar"
        rr = get("filing_years", url)
        if not rr:
            return
        body, ev = rr
        if isinstance(body, dict):
            years = body.get("aar") or body.get("years")
        else:
            years = body
        if not isinstance(years, list):
            out["errors"].append({"source":"filing_years", "state":"ambiguous", "message":"Unknown annual-account year-list schema"})
            return
        safe = sorted({int(y) for y in years if isinstance(y, (str,int)) and re.fullmatch(r"20\d\d", str(y)) and int(y) <= dt.datetime.now().year}, reverse=True)
        out["filing_years_observed"] = True
        if safe:
            out["annual_accounts"]["available_pdf_years"] = safe
            for yr in safe:
                original_index = next(i for i, value in enumerate(years) if str(value) == str(yr))
                prefix = "$" if isinstance(body, list) else "$.aar" if "aar" in body else "$.years"
                claim("annual_accounts", "filed_pdf:"+str(yr),
                      {"year":yr,"official_pdf_url":f"{FIN}/aarsregnskap/kopi/{org}/{yr}"},
                      ev, f"{prefix}[{original_index}]", str(yr))
            out["availability"]["annual_accounts"] = "available"

    def _crawl_site(self, org, homepage, get, out, claim):
        from .siteintel import crawl
        crawl(self, org, homepage, get, out, claim)
        redirect = next((e for e in reversed(out["errors"])
                          if e.get("source") in ("website", "robots") and e.get("redirect_candidate")), None)
        candidate = redirect.get('redirect_candidate') if redirect else None
        if candidate and out["website_identity"] != "exact_org_number_visible":
            # No cross-origin request is followed by the transport. Retry a www
            # alias as a separate candidate, with its own robots and exact proof.
            old, new = urllib.parse.urlsplit(homepage), urllib.parse.urlsplit(candidate)
            if (new.scheme == "https" and not new.username and not new.password and new.port in (None, 443)
                    and new.hostname != old.hostname
                    and new.hostname.removeprefix("www.") == old.hostname.removeprefix("www.")):
                if redirect['source'] == 'robots':
                    candidate = urllib.parse.urlunsplit(('https', new.netloc, old.path or '/', old.query, ''))
                out["site_alias_candidate"] = candidate
                crawl(self, org, candidate, get, out, claim)


class Store:
    """SQLite with immutable source content, latest observed values, historical revisions."""
    def __init__(self, file: Path):
        file.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(file, timeout=0.5)
        try:
            self._initialize()
        except Exception:
            self.db.close()
            raise

    def _initialize(self):
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS snapshots(id TEXT PRIMARY KEY, organization_number TEXT, url TEXT,
              content_sha256 TEXT, first_seen TEXT, content BLOB);
          CREATE TABLE IF NOT EXISTS claims(organization_number TEXT, field TEXT, claim_key TEXT, value_json TEXT,
              snapshot_id TEXT, first_seen TEXT, last_seen TEXT, active INTEGER,
              PRIMARY KEY(organization_number,field,claim_key,value_json));
          CREATE TABLE IF NOT EXISTS change_log(id INTEGER PRIMARY KEY AUTOINCREMENT, organization_number TEXT,
              checked_at TEXT, change_type TEXT, field TEXT, claim_key TEXT, previous_json TEXT, current_json TEXT,
              previous_snapshot TEXT, current_snapshot TEXT);
        """)
        self.db.commit()

    def commit(self, out: dict, raw: list[tuple[str, bytes]]) -> list[dict]:
        try:
            changes = self._commit(out, raw)
            self.db.commit()
            return changes
        except Exception:
            self.db.rollback()
            raise

    def _commit(self, out: dict, raw: list[tuple[str, bytes]]) -> list[dict]:
        org = out["organization_number"]
        now = out["refresh"]["checked_at"]
        if out.get("legal_erasure"):
            # Do not retain legally removed entity details, including older snapshots.
            for table in ("snapshots", "claims", "change_log"):
                self.db.execute(f"DELETE FROM {table} WHERE organization_number=?", (org,))
            out["refresh"]["prior_evidence_preserved"] = False
            out["refresh"]["changes"] = [{"change_type": "legal_erasure", "field": "all", "key": "legal_removed"}]
            return out["refresh"]["changes"]
        for ev in out["source_snapshots"]:
            raw_body = next((b for sid, b in raw if sid == ev["snapshot_id"]), None)
            if raw_body is not None:
                existing = self.db.execute("SELECT content,organization_number FROM snapshots WHERE id=?", (ev["snapshot_id"],)).fetchone()
                if existing and digest(existing[0]) != digest(raw_body):
                    raise ValueError("Stored immutable source snapshot was altered")
                if existing and existing[1] != org:
                    raise ValueError("Snapshot identifier is already scoped to another company")
                self.db.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?,?,?)",
                                (ev["snapshot_id"], org, ev["url"], ev["content_sha256"], ev["retrieved_at"], raw_body))
        # Only deactivate previously published groups when that specific family was successfully observed.
        complete = set(out.get("observed_fields", []))
        current = {}
        for c in out["claims"]:
            current[(c["field"], c["key"], normalized(c["value"]))] = c
        rows = self.db.execute("SELECT field,claim_key,value_json,snapshot_id FROM claims WHERE organization_number=? AND active=1", (org,)).fetchall()
        old = {(r[0], r[1], r[2]): r[3] for r in rows}
        changes = []
        for key, c in current.items():
            if key in old:
                self.db.execute("UPDATE claims SET last_seen=?,snapshot_id=? WHERE organization_number=? AND field=? AND claim_key=? AND value_json=?",
                                (now, c["snapshot_id"], org, *key))
                continue
            predecessor = next(((ok, sid) for ok, sid in old.items() if ok[0] == key[0] and ok[1] == key[1]), None)
            if predecessor:
                self.db.execute("UPDATE claims SET active=0 WHERE organization_number=? AND field=? AND claim_key=?",
                                (org, key[0], key[1]))
            change = {"change_type": "updated" if predecessor else "added", "field": key[0], "key": key[1],
                      "previous": json.loads(predecessor[0][2]) if predecessor else None, "current": c["value"],
                      "previous_snapshot": predecessor[1] if predecessor else None, "current_snapshot": c["snapshot_id"]}
            changes.append(change)
            self.db.execute("INSERT INTO claims VALUES (?,?,?,?,?,?,?,1) ON CONFLICT(organization_number,field,claim_key,value_json) DO UPDATE SET last_seen=excluded.last_seen,snapshot_id=excluded.snapshot_id,active=1",
                            (org, key[0], key[1], key[2], c["snapshot_id"], now, now))
        for key, sid in old.items():
            if (key not in current and key[0] in complete
                and not (key[0] == "annual_accounts" and key[1].startswith("financial:") and not out.get("financials_observed"))
                and not (key[0] == "annual_accounts" and key[1].startswith("filed_pdf:") and not out.get("filing_years_observed"))
                and not (key[0] == "workplaces" and key[1].startswith("subunit:") and not out.get("subunits_complete"))
                and not any(x["field"] == key[0] and x["key"] == key[1] and x["change_type"] == "updated" for x in changes)):
                # If a member disappears in successfully verified updated source, track removal.
                self.db.execute("UPDATE claims SET active=0 WHERE organization_number=? AND field=? AND claim_key=? AND value_json=?", (org, *key))
                changes.append({"change_type": "removed", "field": key[0], "key": key[1], "previous": json.loads(key[2]), "current": None,
                                "previous_snapshot": sid, "current_snapshot": None})
        for c in changes:
            self.db.execute("INSERT INTO change_log(organization_number,checked_at,change_type,field,claim_key,previous_json,current_json,previous_snapshot,current_snapshot) VALUES(?,?,?,?,?,?,?,?,?)",
                            (org, now, c["change_type"], c["field"], c["key"], normalized(c["previous"]), normalized(c["current"]), c["previous_snapshot"], c["current_snapshot"]))
        out["refresh"]["changes"] = changes
        out["refresh"]["prior_evidence_preserved"] = True
        out["refresh"]["persistence_state"] = "committed"
        out["last_known_claims"] = [
            {"field": field, "key": key, "value": json.loads(value), "snapshot_id": sid,
             "last_seen": last_seen, "state": "historical_not_checked_this_run"}
            for field, key, value, sid, last_seen in self.db.execute(
                "SELECT field,claim_key,value_json,snapshot_id,last_seen FROM claims WHERE organization_number=? AND active=1", (org,))
            if (field, key, value) not in current]
        return changes

    def close(self):
        self.db.close()


def run_batch(inputs: list[str], fetcher: Fetcher, dbfile: Path, output: Path, workers: int = 12,
              crawl_web: bool = False, fetch_roles: bool = True, fetch_financials: bool = False,
              fetch_subunits: bool = False, batch_registry: bool = True,
              wikidata: bool = False, site_pages: int = 4,
              filing_years: bool = False, fair_share: bool = True,
              registry_snapshot: Path | None = None, checkpoint: Path | None = None,
              run_id: str | None = None, fetch_groups: bool = False, nav_jobs: bool = False,
              bulk_roles: bool = False, domain_candidates: bool = False, nav_days: int = 7) -> dict:
    """One terminal row for every input, in the original order. Store writes serialized."""
    output.parent.mkdir(parents=True, exist_ok=True)
    from .contract import finalize
    from .runtime import failure_record, atomic_text
    start = time.monotonic()
    run_id = run_id or "fjordtrace-" + utcnow().replace(":", "").replace("+", "-")
    run_started = utcnow()
    try:
        store = Store(dbfile)
    except (OSError, sqlite3.Error) as exc:
        rows = [failure_record(org, "storage", type(exc).__name__, run_id, run_started) for org in inputs]
        atomic_text(output, "".join(normalized(row) + "\n" for row in rows))
        if checkpoint:
            atomic_text(checkpoint, "".join(normalized(row) + "\n" for row in rows))
        return {"input_count": len(inputs), "output_count": len(rows), "published_claims": 0,
                "outbound_requests": 0, "mode": "offline-fixture" if fetcher.fixtures else "live",
                "status_counts": {s: len(rows) if s == "failed" else 0 for s in STATES},
                "elapsed_seconds": round(time.monotonic() - start, 3), "storage_error": type(exc).__name__}
    checkpoint_stream = None
    if checkpoint:
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        checkpoint_stream = checkpoint.open("w", encoding="utf-8", newline="\n")
    def persist(org, record, raw):
        try:
            # Validate/serialize before mutating history. Failed projection must not
            # deactivate previously verified claims.
            from .provenance import bind
            bind(record, raw)
            finalize(record, run_id, run_started, utcnow())
            normalized(record)
            store.commit(record, raw)
            record["changes"] = record["refresh"]["changes"]
            record["synthesis"]["what_changed"] = {"change_count": len(record["changes"]), "changes": record["changes"]}
        except Exception as exc:
            record = failure_record(org, "storage_or_contract", type(exc).__name__, run_id, run_started)
            raw = []
        if checkpoint_stream:
            checkpoint_stream.write(normalized(record) + "\n")
            checkpoint_stream.flush()
            os.fsync(checkpoint_stream.fileno())
        results[org] = (record, raw)
    cache_result = None
    if registry_snapshot is not None and fetcher.fixtures is None:
        from .registry_cache import load_official_snapshot
        try:
            cache_result = load_official_snapshot(registry_snapshot, inputs, fetcher.prefetched)
        except (OSError, ValueError) as exc:
            cache_result = {"error": type(exc).__name__, "fallback": "live_registry"}
    if batch_registry:
        prefetch_registry(fetcher, inputs)
    fetcher.budget.reserve_core(sum(valid_org(org) and org not in fetcher.prefetched
                                    for org in dict.fromkeys(inputs)))
    if bulk_roles and fetch_roles and fetcher.fixtures is None:
        from .roles_archive import prefetch_roles
        prefetch_roles(fetcher, inputs, dbfile.parent / "source-archives")
    if nav_jobs and fetcher.fixtures is None:
        from .nav_jobs import prefetch_jobs
        prefetch_jobs(fetcher, inputs, days=nav_days)
    if wikidata and fetcher.fixtures is None:
        from .coverage import wikidata_website_candidates
        wikidata_website_candidates(fetcher, inputs)
    if fair_share:
        # Adaptive global ceilings prevent one optional family from exhausting
        # the entire batch while other high-value families go untried.
        extra = max(0, fetcher.budget.max_requests - fetcher.budget.count - fetcher.budget.unfetched_core)
        from .coverage import source_caps
        fetcher.budget.set_family_caps(source_caps(fetcher, inputs, extra,
            financials=fetch_financials, roles=fetch_roles, subunits=fetch_subunits,
            crawl_web=crawl_web, site_pages=site_pages, filing_years=filing_years, groups=fetch_groups,
            domain_candidates=domain_candidates))
    unique: dict[str, concurrent.futures.Future] = {}
    results: dict[str, tuple[dict, list[tuple[str, bytes]]]] = {}
    agent = Agent(fetcher, crawl_web=crawl_web, fetch_roles=fetch_roles,
                  fetch_financials=fetch_financials, fetch_subunits=fetch_subunits,
                  site_pages=site_pages, filing_years=filing_years, fetch_groups=fetch_groups,
                  domain_candidates=domain_candidates)
    def measured(org):
        t0 = time.monotonic()
        out, raw = agent.research(org)
        out["runtime_ms"] = round((time.monotonic() - t0) * 1000, 2)
        return out, raw
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers))
    try:
        # Limit submitted jobs to input count; futures are keyed by number to avoid redundant network traffic.
        from .coverage import research_priority
        for number in sorted(dict.fromkeys(inputs),key=lambda org:research_priority(fetcher,org,crawl_web)):
            unique[number] = pool.submit(measured, number)
        by_future = {future: org for org, future in unique.items()}
        try:
            for fut in concurrent.futures.as_completed(by_future, timeout=max(0, fetcher.budget.remaining() - 8)):
                org = by_future[fut]
                try:
                    record, raw = fut.result()
                except Exception as e:
                    record, raw = failure_record(org, "agent", type(e).__name__, run_id, run_started), []
                persist(org, record, raw)
        except concurrent.futures.TimeoutError:
            pass
        for org, fut in unique.items():
            if org not in results:
                fut.cancel()
                persist(org, failure_record(org, "runtime", "Global time budget expired", run_id, run_started), [])
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        if checkpoint_stream:
            checkpoint_stream.close()
    stats = {"input_count": len(inputs), "output_count": 0, "unique_companies": len(unique), "status_counts": {s: 0 for s in STATES},
             "outbound_requests": fetcher.budget.count, "elapsed_seconds": 0, "external_api_cost_usd": 0.0,
             "mode": "offline-fixture" if fetcher.fixtures else "live", "note": "No competition accuracy/recall score inferred",
             "registry_prefetched": len(fetcher.prefetched), "registry_batch_error": fetcher.bulk_error,
             "registry_snapshot": cache_result,
             "wikidata_website_candidates": sum(c.get('discovery_method')=='wikidata_P2333_P856_candidate' for c in fetcher.prefetched_site_candidates.values()),
             "nav_employer_website_candidates": sum(c.get('discovery_method')=='nav_exact_employer_homepage_candidate' for c in fetcher.prefetched_site_candidates.values()),
             "nav_job_feed": fetcher.nav_feed_report,
             "roles_archive": fetcher.roles_archive_report,
             "optional_sources_skipped_budget": fetcher.budget.skipped_extras,
             "family_request_counts": dict(fetcher.budget.family_counts),
             "family_request_caps": dict(fetcher.budget.family_caps)}
    rows = []
    seen = set()
    for org in inputs:
        record = copy.deepcopy(results[org][0])
        if org in seen:
            record["refresh"]["changes"] = []
            record["changes"] = []
            if "synthesis" in record:
                record["synthesis"]["what_changed"] = {"change_count": 0, "changes": []}
        seen.add(org)
        rows.append(normalized(record) + "\n")
        stats["output_count"] += 1
        stats["status_counts"][record["status"]] += 1
    atomic_text(output, "".join(rows))
    store.close()
    stats["request_trace"] = fetcher.request_log
    stats["bytes_received"] = sum(item["bytes"] for item in fetcher.request_log)
    stats["elapsed_seconds"] = round(time.monotonic() - start, 3)
    ms = sorted(rec.get("runtime_ms", 0) for rec, _ in results.values())
    if ms:
        stats["p50_company_ms"] = ms[(len(ms)-1)//2]
        stats["p95_company_ms"] = ms[min(len(ms)-1, int(0.95*len(ms)))]
    stats["published_claims"] = sum(len(rec.get("claims", [])) for rec, _ in results.values())
    stats["profiles_with_verified_identity"] = sum(rec.get("availability",{}).get("legal_identity") == "available" for rec, _ in results.values())
    stats["refresh_change_count"] = sum(len(rec.get("refresh",{}).get("changes", [])) for rec, _ in results.values())
    stats["error_count"] = sum(len(rec.get("errors", [])) for rec, _ in results.values())
    return stats
