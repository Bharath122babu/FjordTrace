"""Evidence-first company research. All production extraction is deterministic.

Uses only the Python standard library; live HTTP is isolated from fixture mode.
Sources are deliberately restricted instead of permitting generic search-result attribution.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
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
UA = "FjordTrace/0.1 (+competition research; contact: configure in submission)"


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
        for key in ("organisasjonsnummer", "orgnr", "organization_number", "company_number", "organizationNumber"):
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

    def claim(self) -> bool:
        with self.lock:
            if self.count >= self.max_requests or time.monotonic() >= self.deadline - 2:
                return False
            self.count += 1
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


class GuardRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        old = urllib.parse.urlsplit(request.full_url)
        nxt = urllib.parse.urlsplit(newurl)
        # Only same host with https; no cross-host credential or DNS pivot.
        if nxt.scheme != "https" or nxt.hostname != old.hostname or nxt.port not in (None, 443):
            raise NetworkError("blocked", "Cross-host or non-HTTPS redirect refused")
        return super().redirect_request(request, fp, code, msg, headers, newurl)


class Fetcher:
    def __init__(self, budget: Budget, fixtures: Path | None = None, timeout: float = 5.0):
        self.budget, self.fixtures, self.timeout = budget, fixtures, timeout
        self.usage: dict[str,int] = {}
        self.usage_lock = threading.Lock()
        self.rate_lock = threading.Lock()
        self.next_request_at = 0.0
        self.opener = urllib.request.build_opener(GuardRedirect())
        self.opener.addheaders = [("User-Agent", UA), ("Accept", "application/json,text/html;q=0.8")]

    def get(self, url: str, orgnr: str, kind: str) -> Response:
        if self.fixtures is not None:
            ext = "html" if kind == "website" else "json"
            p = self.fixtures / orgnr / (kind + "." + ext)
            if not p.exists():
                raise NetworkError("not_available", f"Fixture missing: {kind}")
            body = p.read_bytes()
            return Response(url, 200, body, "2026-10-12T00:00:00+00:00", "text/html" if kind == "website" else "application/json")
        if not self.budget.claim():
            raise NetworkError("failed", "Global request/time budget exceeded")
        with self.usage_lock:
            self.usage[orgnr] = self.usage.get(orgnr, 0) + 1
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise NetworkError("blocked", "Unsafe URL")
        if parsed.hostname != "data.brreg.no":
            self._validate_public_host(parsed.hostname or "")
        timeout = max(0.5, min(self.timeout, self.budget.remaining() - 1))
        if self.budget.remaining() <= 2:
            raise NetworkError("failed", "Deadline reached")
        try:
            # Gentle global pacing, including when many companies are in flight.
            with self.rate_lock:
                delay = self.next_request_at - time.monotonic()
                if delay > 0:
                    time.sleep(min(delay, 0.10))
                self.next_request_at = time.monotonic() + 0.05
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/html;q=0.8"})
            with self.opener.open(req, timeout=timeout) as res:
                size_limit = 850_000 if kind == "website" else 3_000_000
                body = res.read(size_limit + 1)
                if len(body) > size_limit:
                    raise NetworkError("blocked", "Response body too large")
                return Response(res.url, res.status, body, utcnow(), res.headers.get_content_type())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NetworkError("not_available", f"HTTP {e.code}")
            if e.code in (401, 403, 410, 429):
                raise NetworkError("blocked", f"HTTP {e.code}")
            raise NetworkError("failed", f"HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as e:
            raise NetworkError("failed", f"Network unavailable: {type(e).__name__}")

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


class SiteParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.scripts: list[str] = []
        self._script = False
        self._href: str | None = None
        self._linktext = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        d = dict(attrs)
        if tag == "script" and d.get("type") == "application/ld+json":
            self._script = True
        if tag == "a" and d.get("href"):
            self._href, self._linktext = d["href"], ""

    def handle_data(self, data: str):
        if self._script:
            self.scripts.append(data)
        elif data.strip():
            self.parts.append(data)
        if self._href:
            self._linktext += data

    def handle_endtag(self, tag: str):
        if tag == "script":
            self._script = False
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
            "leadership": [], "workplaces": [], "website": None, "jobs": [], "public_activity": [],
            "claims": [], "evidence": [], "source_snapshots": [], "observed_fields": [], "financials_observed": False,
            "availability": {key: "not_available" for key in FAMILIES},
            "refresh": {"checked_at": utcnow(), "changes": [], "prior_evidence_preserved": True},
            "summary": "No verified company information available.", "errors": [], "request_count": 0}


class Agent:
    def __init__(self, fetcher: Fetcher, crawl_web: bool = False, fetch_roles: bool = True, fetch_financials: bool = False):
        self.fetcher, self.crawl_web, self.fetch_roles, self.fetch_financials = fetcher, crawl_web, fetch_roles, fetch_financials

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
                if kind == "website":
                    data: Any = response.body.decode("utf-8", "replace")
                else:
                    data = json.loads(response.body)
                sid = digest((response.url + "\n").encode() + response.body)
                ev = {"snapshot_id": sid, "url": response.url, "requested_url": url,
                      "retrieved_at": response.retrieved_at, "content_sha256": digest(response.body),
                      "source_type": "company_website" if kind == "website" else "official_register",
                      "http_status": response.status, "extraction_method": "deterministic_v1"}
                result["source_snapshots"].append(ev)
                raw_snapshots.append((sid, response.body))
                return data, ev
            except NetworkError as e:
                result["errors"].append({"source": kind, "state": e.kind, "message": str(e)})
                family = {"entity": "legal_identity", "roles": "leadership", "finance": "annual_accounts", "website": "website"}.get(kind)
                if family:
                    result["availability"][family] = e.kind
                return None
            except (UnicodeDecodeError, ValueError, TypeError) as e:
                result["errors"].append({"source": kind, "state": "failed", "message": "Invalid source payload"})
                return None

        item = get("entity", f"{REG}/enheter/{org}")
        if item is None:
            result["status"] = result["availability"]["legal_identity"]
            # BRREG HTTP 410 indicates a legally removed entity; purge any stored copies.
            if any(x.get("source") == "entity" and "HTTP 410" in x.get("message", "") for x in result["errors"]):
                result["legal_erasure"] = True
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
        for key, val in legal.items():
            claim("legal_identity", key, val, ev, selectors[key])
        result["availability"]["legal_identity"] = "available"
        result["observed_fields"].extend(["legal_identity", "workplaces", "website", "annual_accounts"])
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
                    for group in roles.get("rollegrupper", []):
                        for role in group.get("roller", []):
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
                            claim("leadership", f"role:{role_type.get('kode','unknown')}:{fullname}", relation, revid, "$.rollegrupper[*].roller[*]")
                    result["availability"]["leadership"] = "available" if result["leadership"] else "not_available"
        if legal["registered_address"]:
            result["workplaces"].append({"kind": "registered_address", "address": legal["registered_address"]})
            claim("workplaces", "registered_address", legal["registered_address"], ev, "$.forretningsadresse")
            result["availability"]["workplaces"] = "available"
        homepage = entity.get("hjemmeside")
        if isinstance(homepage, str) and homepage.strip():
            domain = homepage.strip()
            if not domain.startswith(("https://", "http://")):
                domain = "https://" + domain
            u = urllib.parse.urlsplit(domain)
            if u.scheme == "https" and u.hostname and u.port in (None, 443) and not u.username and not u.password:
                result["website"] = domain
                result["availability"]["website"] = "available"
                claim("website", "registry_website", domain, ev, "$.hjemmeside")
                if self.crawl_web:
                    self._crawl_site(org, domain, get, result, claim)
            else:
                result["availability"]["website"] = "ambiguous"
        if self.fetch_financials:
            self._finance(org, get, result, claim)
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
                   (s == "verified company website" and not result["website"])]
        if unknown:
            segments.append("Not established: " + ", ".join(unknown) + ".")
        result["summary"] = " ".join(segments)
        result["evidence"] = result["source_snapshots"]  # immutable snapshot pointers
        result["request_count"] = self.fetcher.usage.get(org, 0)
        return result, raw_snapshots

    def _finance(self, org, get, out, claim):
        url = f"{FIN}?{urllib.parse.urlencode({'orgNummer': org})}"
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
        for account in accounts:
            if not isinstance(account, dict):
                continue
            ident = ((account.get("virksomhet") or {}).get("organisasjonsnummer"))
            period = (account.get("regnskapsperiode") or {}).get("tilDato")
            if str(ident or "") == org and isinstance(period, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", period):
                matching.append(account)
        if not matching:
            out["availability"]["annual_accounts"] = "ambiguous"
            out["errors"].append({"source": "finance", "state": "ambiguous", "message": "No exact-entity accounts with dated reporting period"})
            return
        out["financials_observed"] = True
        account = max(matching, key=lambda a: a["regnskapsperiode"]["tilDato"])
        period = account["regnskapsperiode"]["tilDato"]
        mapping = {"revenue": ("resultatregnskapResultat", "driftsresultat", "driftsinntekter", "sumDriftsinntekter"),
                   "operating_profit": ("resultatregnskapResultat", "driftsresultat", "driftsresultat"),
                   "net_profit": ("resultatregnskapResultat", "aarsresultat"),
                   "assets": ("eiendeler", "sumEiendeler"),
                   "equity_and_liabilities": ("egenkapitalGjeld", "sumEgenkapitalGjeld")}
        figures = {}
        for key, path in mapping.items():
            value = account
            for part in path:
                value = value.get(part) if isinstance(value, dict) else None
            if type(value) in (int, float) and abs(value) < 10**18:
                figures[key] = {"amount": value, "currency": account.get("valuta"), "period_end": period, "unit": "as_reported"}
                claim("annual_accounts", f"financial:{period}:{key}", figures[key], ev, "$." + ".".join(path), period)
        if figures:
            out["annual_accounts"]["figures"] = figures
            out["annual_accounts"]["history"] = [{"period_end": period, "figures": figures}]
            out["availability"]["annual_accounts"] = "available"

    def _crawl_site(self, org, homepage, get, out, claim):
        u = urllib.parse.urlsplit(homepage)
        if self.fetcher.fixtures is None:
            # urllib.robotparser itself makes network requests uncounted; fetch robots under our budget instead.
            robots_url = f"https://{u.hostname}/robots.txt"
            try:
                raw = self.fetcher.get(robots_url, org, "robots")
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(raw.body.decode("utf-8", "replace").splitlines())
                if not rp.can_fetch(UA, homepage):
                    out["availability"]["website"] = "blocked"
                    out["errors"].append({"source": "website", "state": "blocked", "message": "robots.txt disallows crawl"})
                    return
            except NetworkError as e:
                # Do not assume access is permitted when robots status is unknown.
                out["errors"].append({"source": "robots", "state": e.kind, "message": "Robots policy not established"})
                return
        rr = get("website", homepage)
        if not rr:
            return
        page, ev = rr
        if not isinstance(page, str):
            return
        cleaned = re.sub(r"\D", "", html.unescape(page))
        # Exact number must appear in site content, allowing separators, not merely in URL.
        if not re.search(r"(?<!\d)" + r"[ \.\-]{0,3}".join(org) + r"(?!\d)", html.unescape(page)):
            out["errors"].append({"source": "website", "state": "ambiguous", "message": "Homepage does not independently state matching organisation number; website claims withheld"})
            return
        parsed = SiteParser()
        parsed.feed(page)
        def exact_organization(obj):
            if not isinstance(obj, dict):
                return False
            ident = obj.get("identifier") or obj.get("taxID")
            if isinstance(ident, dict):
                ident = ident.get("value")
            return str(ident or "") == org
        for obj in parsed.jsonld():
            kind = obj.get("@type", "")
            if isinstance(kind, list):
                kind = " ".join(map(str, kind))
            if "JobPosting" in kind:
                title = obj.get("title")
                date = obj.get("datePosted")
                if exact_organization(obj.get("hiringOrganization")) and isinstance(title, str) and isinstance(date, str) and re.match(r"\d{4}-\d\d-\d\d", date):
                    job = {"title": title[:200], "posted": date, "url": obj.get("url") or homepage}
                    out["jobs"].append(job)
                    claim("jobs", f"job:{date}:{title[:120]}", job, ev, "jsonld:JobPosting.datePosted", date[:10])
            if "NewsArticle" in kind or "BlogPosting" in kind:
                title = obj.get("headline") or obj.get("name")
                date = obj.get("datePublished")
                if exact_organization(obj.get("publisher")) and isinstance(title, str) and isinstance(date, str) and re.match(r"\d{4}-\d\d-\d\d", date):
                    story = {"title": title[:200], "published": date, "url": obj.get("url") or homepage}
                    out["public_activity"].append(story)
                    claim("public_activity", f"story:{date}:{title[:120]}", story, ev, "jsonld:NewsArticle.datePublished", date[:10])
        for group in ("jobs", "public_activity"):
            if out[group]:
                out["availability"][group] = "available"


class Store:
    """SQLite with immutable source content, latest observed values, historical revisions."""
    def __init__(self, file: Path):
        file.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(file)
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
        org = out["organization_number"]
        now = out["refresh"]["checked_at"]
        if out.get("legal_erasure"):
            # Do not retain legally removed entity details, including older snapshots.
            for table in ("snapshots", "claims", "change_log"):
                self.db.execute(f"DELETE FROM {table} WHERE organization_number=?", (org,))
            self.db.commit()
            out["refresh"]["prior_evidence_preserved"] = False
            out["refresh"]["changes"] = [{"change_type": "legal_erasure", "field": "all", "key": "legal_removed"}]
            return out["refresh"]["changes"]
        for ev in out["source_snapshots"]:
            raw_body = next((b for sid, b in raw if sid == ev["snapshot_id"]), None)
            if raw_body is not None:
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
                and not any(x["field"] == key[0] and x["key"] == key[1] and x["change_type"] == "updated" for x in changes)):
                # If a member disappears in successfully verified updated source, track removal.
                self.db.execute("UPDATE claims SET active=0 WHERE organization_number=? AND field=? AND claim_key=? AND value_json=?", (org, *key))
                changes.append({"change_type": "removed", "field": key[0], "key": key[1], "previous": json.loads(key[2]), "current": None,
                                "previous_snapshot": sid, "current_snapshot": None})
        for c in changes:
            self.db.execute("INSERT INTO change_log(organization_number,checked_at,change_type,field,claim_key,previous_json,current_json,previous_snapshot,current_snapshot) VALUES(?,?,?,?,?,?,?,?,?)",
                            (org, now, c["change_type"], c["field"], c["key"], normalized(c["previous"]), normalized(c["current"]), c["previous_snapshot"], c["current_snapshot"]))
        self.db.commit()
        out["refresh"]["changes"] = changes
        out["refresh"]["prior_evidence_preserved"] = True
        return changes

    def close(self):
        self.db.close()


def run_batch(inputs: list[str], fetcher: Fetcher, dbfile: Path, output: Path, workers: int = 12,
              crawl_web: bool = False, fetch_roles: bool = True, fetch_financials: bool = False) -> dict:
    """One terminal row for every input, in the original order. Store writes serialized."""
    output.parent.mkdir(parents=True, exist_ok=True)
    store = Store(dbfile)
    unique: dict[str, concurrent.futures.Future] = {}
    results: dict[str, tuple[dict, list[tuple[str, bytes]]]] = {}
    agent = Agent(fetcher, crawl_web=crawl_web, fetch_roles=fetch_roles, fetch_financials=fetch_financials)
    def measured(org):
        t0 = time.monotonic()
        out, raw = agent.research(org)
        out["runtime_ms"] = round((time.monotonic() - t0) * 1000, 2)
        return out, raw
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers))
    start = time.monotonic()
    try:
        # Limit submitted jobs to input count; futures are keyed by number to avoid redundant network traffic.
        for number in dict.fromkeys(inputs):
            unique[number] = pool.submit(measured, number)
        done, pending = concurrent.futures.wait(list(unique.values()), timeout=max(0, fetcher.budget.remaining() - 2))
        for org, fut in unique.items():
            if fut in done:
                try:
                    results[org] = fut.result()
                except Exception as e:
                    record = company_envelope(org)
                    record["status"] = "failed"
                    record["errors"].append({"source": "agent", "state": "failed", "message": type(e).__name__})
                    results[org] = (record, [])
            else:
                fut.cancel()
                fallback = company_envelope(org)
                fallback["status"] = "failed"
                fallback["availability"] = dict.fromkeys(FAMILIES, "failed")
                fallback["errors"].append({"source": "runtime", "state": "failed", "message": "Global time budget expired"})
                results[org] = (fallback, [])
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    stats = {"input_count": len(inputs), "output_count": 0, "unique_companies": len(unique), "status_counts": {s: 0 for s in STATES},
             "outbound_requests": fetcher.budget.count, "elapsed_seconds": 0, "external_api_cost_usd": 0.0,
             "mode": "offline-fixture" if fetcher.fixtures else "live", "note": "No competition accuracy/recall score inferred"}
    with output.open("w", encoding="utf-8") as stream:
        for org in inputs:
            record, raw = results[org]
            # The result on duplicate input gets a fresh no-op refresh, but one output row per input.
            store.commit(record, raw)
            stream.write(normalized(record) + "\n")
            stats["output_count"] += 1
            stats["status_counts"][record["status"]] += 1
    store.close()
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
