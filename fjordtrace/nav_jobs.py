"""Bounded official NAV vacancy discovery; candidates never prove employer identity.

The public token is for experiments. A registered consumer token can be supplied
via NAV_FEED_TOKEN for an authorized deployment. Neither token is persisted.
"""
from __future__ import annotations
import datetime as dt
import email.utils
import json
import os
import re
import time
import urllib.parse
from .core import NetworkError, digest, valid_org, REG

BASE = "https://pam-stilling-feed.nav.no"


def instant(value):
    if not isinstance(value, str):
        raise ValueError("Missing source date")
    result = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Source date must include timezone")
    return result.astimezone(dt.timezone.utc)


def extract_job(obj: dict, org: str, now=None, *, subunit: dict | None = None) -> dict | None:
    """Exact employer, active state, valid publication and unexpired source."""
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        data = payload(obj)
        ident = str(data["employer"]["orgnr"])
        uid = obj["uuid"]
        if (not valid_org(ident) or not valid_org(org) or obj["status"] != "ACTIVE"
            or not isinstance(uid, str) or not re.fullmatch(r"[a-f0-9-]{36}", uid)
            or data.get("uuid") not in (None, uid)):
            return None
        if ident != org and (not isinstance(subunit, dict)
            or str(subunit.get("organisasjonsnummer")) != ident
            or str(subunit.get("overordnetEnhet")) != org
            or subunit.get("slettedato")):
            return None
        posted, expires = instant(data["published"]), instant(data["expires"])
        if posted > now or expires <= now or expires < posted:
            return None
        title = data["title"]
        if not isinstance(title, str) or not 3 <= len(title.strip()) <= 240:
            return None
        return {"id": uid, "title": title.strip(), "posted": posted.date().isoformat(),
                "expires": expires.isoformat(), "employer_orgnr": ident,
                "legal_orgnr": org,
                "employer_relationship": "exact_legal_entity" if ident == org else "official_registered_subunit",
                "url": "https://arbeidsplassen.nav.no/stillinger/stilling/" + uid,
                "source_type": "official_nav_vacancy_feed", "status": "ACTIVE"}
    except (ValueError, KeyError, TypeError):
        return None


def payload(obj: dict) -> dict:
    """The live service uses ad_content; old documentation calls it json."""
    data = obj.get("ad_content", obj.get("json"))
    if not isinstance(data, dict):
        raise ValueError("Missing NAV detail payload")
    if "ad_content" in obj and "json" in obj and obj["ad_content"] != obj["json"]:
        raise ValueError("Conflicting NAV payloads")
    return data


def source_evidence(response, org: str):
    return {"snapshot_id": digest((org + response.url + "\n").encode() + response.body),
            "url": response.url, "requested_url": response.url,
            "retrieved_at": response.retrieved_at, "content_sha256": digest(response.body),
            "source_type": "official_job_feed", "http_status": response.status,
            "extraction_method": "nav_exact_employer_active_v1"}


def safe_feed_url(path: str, *, entry=False):
    url = urllib.parse.urljoin(BASE, path)
    p = urllib.parse.urlsplit(url)
    uid = r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}'
    route = r'/api/v1/feedentry/'+uid if entry else r'/api/v1/feed(?:/'+uid+r')?'
    valid_query = not p.query or (not entry and re.fullmatch(r'pageSize=[1-9]\d{0,3}',p.query)
                                and int(p.query.split('=')[1]) <= 2000)
    if (p.scheme != "https" or p.hostname != "pam-stilling-feed.nav.no"
        or p.username or p.password or p.port not in (None, 443)
        or not re.fullmatch(route,p.path) or not valid_query or p.fragment):
        raise ValueError("Unexpected NAV feed URL")
    return url


def candidate_name(name):
    # A name is only a detail-fetch filter; exact orgnr is mandatory afterwards.
    return re.sub(r"[^\w]", "", str(name).casefold())


def candidate_index(legal_names):
    exact, stems = set(), set()
    for legal in legal_names:
        exact.add(candidate_name(legal))
        target = re.findall(r'\w+',str(legal).casefold())
        if target and target[-1] in {'as','asa','ans','da','enk'}:
            target = target[:-1]
        # Preserve word boundaries and require a substantial legal-name stem.
        if target and len(''.join(target)) >= 6:
            stems.add(tuple(target))
    return {'exact':exact,'stems':stems,'lengths':{len(t) for t in stems}}


def candidate_business(name, index):
    """Name/branch variants select details only; they cannot prove affiliation."""
    words = re.findall(r'\w+',str(name).casefold())
    return (''.join(words) in index['exact'] or
            any(tuple(words[:n]) in index['stems'] for n in index['lengths'] if n <= len(words)))


def feed_page_url(path, page_size=2000):
    if type(page_size) is not int or not 1 <= page_size <= 2000:
        raise ValueError('Invalid bounded NAV page size')
    p = urllib.parse.urlsplit(safe_feed_url(path))
    return urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,'pageSize='+str(page_size),''))


def employer_site(data):
    employer = data.get('employer')
    if not isinstance(employer,dict):return None
    value = employer.get('homepage')
    if not isinstance(value,str) or not value.strip() or len(value)>1800 or any(c.isspace() for c in value):
        return None
    value = value.strip()
    if value.startswith('http://'):value = 'https://'+value[7:]
    elif not value.startswith('https://'):value = 'https://'+value
    try:
        from .safe_transport import validate_url
        p = validate_url(value)
        return urllib.parse.urlunsplit((p.scheme,p.netloc,p.path or '/',p.query,''))
    except ValueError:
        return None


def prefetch_jobs(fetcher, orgs: list[str], max_requests=60, days=7, page_size=2000):
    targets = {o for o in orgs if valid_org(o)}
    names = set()
    for org in targets:
        response = fetcher.prefetched.get(org)
        if response:
            name = json.loads(response.body).get('navn')
            if isinstance(name,str): names.add(name)
    names.discard("")
    name_index = candidate_index(names)
    now = dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(days=days)
    report = {"provider": "NAV official vacancy feed", "discovery_since": since.isoformat(),
              "complete_population_scan": False, "pages": 0, "detail_requests": 0,
              "requests": 0, "active_exact_employer_jobs": 0,
              "page_size":page_size, "feed_entries_observed":0, "unique_ads_observed":0,
              "permission": "public_token_experiment", "state": "partial"}
    fetcher.nav_feed_report = report
    stop_at = time.monotonic() + min(120.0, fetcher.budget.remaining() * .15)
    limit = min(max_requests, max(0, (fetcher.budget.max_requests - fetcher.budget.count - fetcher.budget.unfetched_core) // 10))
    if not names or limit < 2:
        report["state"] = "blocked_budget_or_no_legal_names"
        return
    def get(url, kind, headers=None):
        report["requests"] += 1
        return fetcher.get(url, "_nav_feed", kind, **({"headers": headers} if headers else {}))
    subunit_cache, websites = {}, {}
    try:
        token = os.environ.get("NAV_FEED_TOKEN")
        if token:
            report["permission"] = "operator_supplied_consumer_token"
        else:
            response = get(BASE + "/api/publicToken", "nav_token")
            match = re.search(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", response.body.decode())
            if not match:
                raise ValueError("Public experiment token unavailable")
            token = match.group()
        if "\n" in token or "\r" in token:
            raise ValueError("Invalid token")
        auth = {"Authorization": "Bearer " + token}
        url = feed_page_url(BASE + "/api/v1/feed",page_size)
        latest, visited = {}, set()
        detail_reserve = min(16, max(1, limit // 3))
        index_stop = stop_at - min(40.0, max(0.0, (stop_at-time.monotonic()) * .40))
        while url and report["requests"] < limit - detail_reserve and time.monotonic() < index_stop:
            if url in visited:
                raise ValueError("NAV feed pagination cycle")
            visited.add(url)
            headers = {**auth, "If-Modified-Since": email.utils.format_datetime(since, usegmt=True)} if report["pages"] == 0 else auth
            response = get(url, "nav_index", headers)
            page = json.loads(response.body)
            report["pages"] += 1
            for item in page.get("items", []):
                report['feed_entries_observed'] += 1
                header = item.get("_feed_entry", {})
                uid = header.get("uuid")
                when = instant(item.get("date_modified"))
                if when > now or not uid:
                    continue
                if uid not in latest or when >= latest[uid][0]:
                    latest[uid] = (when, item)
            next_url = page.get("next_url")
            url = feed_page_url(next_url,page_size) if next_url else None
        report["reached_feed_end"] = url is None
        report['unique_ads_observed'] = len(latest)
        for _, item in sorted(latest.values(), key=lambda row: row[0], reverse=True):
            header = item.get("_feed_entry", {})
            if header.get("status") != "ACTIVE" or not candidate_business(header.get("businessName", ""),name_index):
                continue
            if report["requests"] >= limit or time.monotonic() >= stop_at:
                break
            response = get(safe_feed_url(item["url"], entry=True), "nav_job", auth)
            report["detail_requests"] += 1
            obj = json.loads(response.body)
            if obj.get("status") != "ACTIVE":
                report["inactive_details_skipped"] = report.get("inactive_details_skipped", 0) + 1
                continue
            org = str((payload(obj).get("employer") or {}).get("orgnr", ""))
            parent, link = org, None
            if org not in targets and valid_org(org) and report["requests"] < limit:
                try:
                    link = subunit_cache.get(org)
                    if link is None:
                        link = get(REG + "/underenheter/" + org, "nav_subunit_identity")
                        subunit_cache[org] = link
                    unit = json.loads(link.body)
                    if str(unit.get("organisasjonsnummer")) == org:
                        parent = str(unit.get("overordnetEnhet", ""))
                except (NetworkError, ValueError, TypeError):
                    report["unresolved_employer_ids"] = report.get("unresolved_employer_ids", 0) + 1
                    continue
            if parent in targets and extract_job(obj, parent, now, subunit=json.loads(link.body) if link else None):
                fetcher.prefetched_jobs.setdefault(parent, []).append(response)
                if link:
                    fetcher.prefetched_job_links[obj["uuid"]] = link
                report["active_exact_employer_jobs"] += 1
                website = employer_site(payload(obj))
                if website:
                    websites.setdefault(parent,{})[website] = {
                        'url':website,'retrieved_at':response.retrieved_at,'discovery_url':response.url,
                        'discovery_method':'nav_exact_employer_homepage_candidate',
                        'employer_orgnr':org,'legal_orgnr':parent,'publication_evidence':False}
    except (NetworkError, ValueError, KeyError, TypeError, UnicodeError) as exc:
        # Never include headers, token-bearing exception text, or personal contacts.
        report["state"] = "partial_source_error"
        report["error_class"] = type(exc).__name__
    for org, candidates in websites.items():
        if len(candidates)==1 and org not in fetcher.prefetched_site_candidates:
            fetcher.prefetched_site_candidates[org] = next(iter(candidates.values()))
    report['employer_website_candidates'] = sum(len(c)==1 for c in websites.values())
