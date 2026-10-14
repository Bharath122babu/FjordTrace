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
    prefix = "/api/v1/feedentry/" if entry else "/api/v1/feed"
    if (p.scheme != "https" or p.hostname != "pam-stilling-feed.nav.no"
        or p.username or p.password or p.port not in (None, 443)
        or not p.path.startswith(prefix) or p.query or p.fragment):
        raise ValueError("Unexpected NAV feed URL")
    return url


def candidate_name(name):
    # A name is only a detail-fetch filter; exact orgnr is mandatory afterwards.
    return re.sub(r"[^\w]", "", str(name).casefold())


def prefetch_jobs(fetcher, orgs: list[str], max_requests=60, days=30):
    targets = {o for o in orgs if valid_org(o)}
    names = set()
    for org in targets:
        response = fetcher.prefetched.get(org)
        if response:
            names.add(candidate_name(json.loads(response.body).get("navn", "")))
    names.discard("")
    now = dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(days=days)
    report = {"provider": "NAV official vacancy feed", "discovery_since": since.isoformat(),
              "complete_population_scan": False, "pages": 0, "detail_requests": 0,
              "requests": 0, "active_exact_employer_jobs": 0,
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
        url = BASE + "/api/v1/feed"
        latest, visited = {}, set()
        detail_reserve = min(8, max(1, limit // 3))
        index_stop = stop_at - min(20.0, max(0.0, (stop_at-time.monotonic()) * .30))
        while url and report["requests"] < limit - detail_reserve and time.monotonic() < index_stop:
            if url in visited:
                raise ValueError("NAV feed pagination cycle")
            visited.add(url)
            headers = {**auth, "If-Modified-Since": email.utils.format_datetime(since, usegmt=True)} if report["pages"] == 0 else auth
            response = get(url, "nav_index", headers)
            page = json.loads(response.body)
            report["pages"] += 1
            for item in page.get("items", []):
                header = item.get("_feed_entry", {})
                uid = header.get("uuid")
                when = instant(item.get("date_modified"))
                if when > now or not uid:
                    continue
                if uid not in latest or when >= latest[uid][0]:
                    latest[uid] = (when, item)
            next_url = page.get("next_url")
            url = safe_feed_url(next_url) if next_url else None
        report["reached_feed_end"] = url is None
        for _, item in sorted(latest.values(), key=lambda row: row[0], reverse=True):
            header = item.get("_feed_entry", {})
            if header.get("status") != "ACTIVE" or candidate_name(header.get("businessName", "")) not in names:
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
                    link = get(REG + "/underenheter/" + org, "nav_subunit_identity")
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
    except (NetworkError, ValueError, KeyError, TypeError, UnicodeError) as exc:
        # Never include headers, token-bearing exception text, or personal contacts.
        report["state"] = "partial_source_error"
        report["error_class"] = type(exc).__name__
