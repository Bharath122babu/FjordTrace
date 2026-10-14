"""Evidence-constrained, budget-aware first-party site exploration.

It publishes ONLY claims on exact-entity verified websites and never treats
search results/brand similarity/social profiles as ownership evidence.
"""
from __future__ import annotations
from datetime import date
import json
import re
import urllib.parse
import urllib.robotparser
from typing import Any

from .core import NetworkError, SiteParser, UA, valid_org

SOCIAL = ("linkedin.com", "facebook.com", "instagram.com", "youtube.com", "github.com")
TOPICS = {
 "identity": (("kontakt", "contact", "om-oss", "about", "impressum", "legal", "personvern", "privacy", "organisasjon"), 2),
 "jobs": (("karriere", "career", "jobb", "stilling", "vacanc", "ledige", "recruit", "join-us"), 3),
 "public_activity": (("nyhet", "news", "aktuelt", "press", "blogg", "article", "siste"), 2),
}


def same_origin(url: str, origin: str) -> bool:
    p, root = urllib.parse.urlsplit(url), urllib.parse.urlsplit(origin)
    return bool(p.scheme == "https" and p.hostname == root.hostname and p.port in (None, 443)
                and not p.username and not p.password and len(url) < 1800)


def orgs_in_visible(text: str) -> set[str]:
    possible = re.findall(r"(?<!\d)(?:\d[ .-]{0,3}){8}\d(?!\d)", text)
    return {x for v in possible if (x := re.sub(r"\D", "", v)) and valid_org(x)}


def parse_page(page: str) -> tuple[SiteParser, str]:
    parser = SiteParser()
    parser.feed(page[:2_000_000])
    return parser, " ".join(parser.parts)


def link_candidates(parser: SiteParser, page_url: str, root: str, seen: set[str]) -> dict[str, list[str]]:
    ranked = {k: [] for k in TOPICS}
    # Favour explicitly linked real pages over guessed endpoints or a random crawl.
    for href, label in parser.links:
        url = urllib.parse.urljoin(page_url, href.strip())
        if not same_origin(url, root):
            continue
        clean = urllib.parse.urldefrag(url)[0]
        if clean in seen:
            continue
        combined = (urllib.parse.urlsplit(clean).path + " " + label).lower()
        for topic, (tokens, _) in TOPICS.items():
            if any(token in combined for token in tokens):
                if clean not in ranked[topic]:
                    ranked[topic].append(clean)
    # links ranked deterministically; longer paths preferred over sitewide home/contact repeated links
    for kind in ranked:
        ranked[kind].sort(key=lambda u: (-sum(token in u.lower() for token in TOPICS[kind][0]),len(u),u))
    return ranked


def _jsonld_types(obj: dict) -> set[str]:
    kind = obj.get("@type", "")
    return set(map(str, kind if isinstance(kind, list) else [kind]))


def exact_organization(obj: Any, org: str, legal_name: str) -> bool:
    if not isinstance(obj, dict):
        return False
    ident = obj.get("identifier") or obj.get("taxID")
    if isinstance(ident, list):
        return any(exact_organization({"identifier": v}, org, legal_name) for v in ident)
    if isinstance(ident, dict):
        ident = ident.get("value")
    if ident:
        return re.sub(r"\D", "", str(ident)) == org
    # Exact legal-name evidence can corroborate an already identity-verified
    # first-party website; never use fuzzy brand similarity to bridge entities.
    name = obj.get('name')
    if isinstance(name, str) and legal_name and re.sub(r'\s+', ' ', name.strip()).casefold() == re.sub(r'\s+', ' ', legal_name.strip()).casefold():
        return True
    return False


def site_publisher(obj: Any, org: str, legal_name: str, source_url: str) -> bool:
    """Corroborate a publisher on an already exact-entity verified website.

    Explicit identifiers always take precedence. A publisher URL on the proven
    origin supports only attribution as a company-site publication, not its
    subject's ownership or the truth of promotional statements.
    """
    if not isinstance(obj, dict):
        return False
    if obj.get("identifier") or obj.get("taxID"):
        return exact_organization(obj, org, legal_name)
    return exact_organization(obj, org, legal_name) or same_origin(str(obj.get("url", "")), source_url)


def valid_date(s: Any) -> str | None:
    if not isinstance(s, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[Tt ].{1,30})?", s):
        return None
    try:
        value = date.fromisoformat(s[:10])
        if value > date.today():
            return None
        return value.isoformat()
    except ValueError:
        return None


def extract_document(page: str, parser: SiteParser, org: str, legal_name: str,
                     source_url: str, ev: dict, out: dict, claim) -> None:
    """Typed JSON-LD extractors with source-page URL and reporting date."""
    emitted = {(c["field"], c["key"]) for c in out["claims"]}
    for obj in parser.jsonld():
        kinds = _jsonld_types(obj)
        if (kinds & {"Organization", "Corporation", "LocalBusiness"}) and exact_organization(obj, org, legal_name):
            description = obj.get('description')
            if isinstance(description,str) and 15 <= len(description.strip()) <= 1800:
                key='self_description:'+urllib.parse.urlsplit(source_url).hostname
                if ('website',key) not in emitted:
                    claim('website',key,{"text":description.strip(),"nature":"company_self_description"},ev,'jsonld:Organization.description')
                    emitted.add(('website',key))
            phone=obj.get('telephone')
            if isinstance(phone,str) and 4 <= len(phone.strip()) <= 40:
                key='declared_phone:'+phone.strip()
                if ('website',key) not in emitted:
                    claim('website',key,phone.strip(),ev,'jsonld:Organization.telephone')
                    emitted.add(('website',key))
        if "JobPosting" in kinds:
            period = valid_date(obj.get("datePosted"))
            title = obj.get("title")
            issuer = obj.get("hiringOrganization")
            target = obj.get("url") or source_url
            expires = obj.get("validThrough")
            if expires:
                # Expired or malformed validity dates cannot represent current hiring.
                try:
                    if date.fromisoformat(str(expires)[:10]) < date.today():
                        continue
                except ValueError:
                    continue
            if not (period and isinstance(title, str) and 3 <= len(title.strip()) <= 200
                    and exact_organization(issuer, org, legal_name) and same_origin(str(target), source_url)):
                continue
            # Distinct postings use their canonical first-party URL.
            key = "job:" + urllib.parse.urldefrag(str(target))[0].lower()
            if ("jobs", key) in emitted:
                continue
            job = {"title": title.strip(), "posted": period, "url": target}
            out["jobs"].append(job)
            claim("jobs", key, job, ev, "jsonld:JobPosting", period)
            emitted.add(("jobs", key))
        if "NewsArticle" in kinds or "BlogPosting" in kinds:
            period = valid_date(obj.get("datePublished"))
            title = obj.get("headline") or obj.get("name")
            publisher = obj.get("publisher")
            target = obj.get("url") or source_url
            if not (period and isinstance(title, str) and 3 <= len(title.strip()) <= 240
                    and site_publisher(publisher, org, legal_name, source_url) and same_origin(str(target), source_url)):
                continue
            key = "story:" + urllib.parse.urldefrag(str(target))[0].lower()
            if ("public_activity", key) in emitted:
                continue
            story = {"title": title.strip(), "published": period, "url": target,
                     "source_type": "verified_company_site_publication"}
            out["public_activity"].append(story)
            claim("public_activity", key, story, ev, "jsonld:NewsArticle", period)
            emitted.add(("public_activity", key))
    for k in ("jobs", "public_activity"):
        if out[k]:
            out["availability"][k] = "available"


def crawl(agent, org: str, homepage: str, get, out: dict, claim) -> None:
    """Two-phase discovery: establish website identity, THEN extract pages.

    Request priority: robots -> homepage -> contact proof -> careers -> news.
    At most 7 HTML documents plus robots, with per-request global budgets.
    """
    root = urllib.parse.urlsplit(homepage)
    origin = f"https://{root.hostname}"
    allowed = None
    if agent.fetcher.fixtures is None:
        try:
            res = agent.fetcher.get(origin + "/robots.txt", org, "robots")
            rp = urllib.robotparser.RobotFileParser()
            rp.parse(res.body.decode("utf-8", "replace").splitlines())
            allowed = rp
        except NetworkError as e:
            if e.kind != "not_available" or str(e) != "HTTP 404":
                for field in ("website", "jobs", "public_activity"):
                    out["availability"][field] = e.kind
                error = {"source": "robots", "state": e.kind, "message": "Cannot establish robots permissions"}
                if getattr(e, 'redirect_candidate', None):
                    # Discovery only: the alias needs a fresh robots request and
                    # independent exact company identity before any publication.
                    error['redirect_candidate'] = e.redirect_candidate
                out["errors"].append(error)
                return
    def can_fetch(url):
        import os
        return same_origin(url, homepage) and (allowed is None or allowed.can_fetch(os.environ.get("FJORDTRACE_USER_AGENT", UA), url))
    pages = []
    seen = set()
    def open_page(url):
        url = urllib.parse.urldefrag(url)[0]
        if url in seen or not can_fetch(url):
            return None
        seen.add(url)
        rr = get("website", url)
        if rr and isinstance(rr[0], str):
            parser, visible = parse_page(rr[0])
            page = (url, parser, visible, rr[1])
            pages.append(page)
            return page
        return None

    initial = open_page(homepage)
    if not initial:
        for field in ("website", "jobs", "public_activity"):
            out["availability"][field] = "blocked"
        out["website_identity"] = "unverified_source_blocked"
        return
    pool = [initial]
    proof = None
    multiple = False
    def check_identity(page):
        nums = orgs_in_visible(page[2])
        return org in nums and len(nums) == 1, len(nums) > 1
    for page in pool:
        ok, mult = check_identity(page)
        if mult:
            multiple = True
        if ok:
            proof = page
            break
    if not proof and not multiple:
        links = link_candidates(initial[1], initial[0], homepage, seen)["identity"]
        for url in links[:4]:
            page = open_page(url)
            if page is None:
                continue
            ok, mult = check_identity(page)
            if mult:
                multiple = True
                break
            if ok:
                proof = page
                break
    if multiple or not proof:
        out["website_identity"] = "ambiguous_multiple_org_numbers" if multiple else "ambiguous"
        out["availability"]["website"] = "ambiguous"
        out["availability"]["jobs"] = out["availability"]["public_activity"] = "ambiguous"
        out["errors"].append({"source": "website", "state": "ambiguous", "message": "Website does not uniquely expose the exact legal organisation number on verified pages"})
        return
    out["website_identity"] = "exact_org_number_visible"
    out["website"] = homepage
    out["availability"]["website"] = "available"
    out["availability"]["jobs"] = out["availability"]["public_activity"] = "blocked"
    claim("website", "verified_site_identity", homepage, proof[3], "html:visible_exact_orgnr")
    # Accept only verified first-party declarations. Never infer social account ownership.
    declared = set()
    for url, parser, _, ev in pages:
        for href, label in parser.links:
            if href.lower().startswith("mailto:"):
                addr = urllib.parse.unquote(href[7:].split("?", 1)[0]).strip().lower()
                if (re.fullmatch(r"[a-z0-9._+%-]{1,64}@[a-z0-9.-]{1,255}", addr)
                    and addr.split("@")[-1] == root.hostname
                    and addr.split("@", 1)[0].split("+", 1)[0] in {"info", "kontakt", "post", "contact", "sales", "support", "hello"}):
                    key = "declared_generic_contact:" + addr
                    if key not in declared:
                        claim("website", key, addr, ev, "html:mailto")
                        declared.add(key)
            dest = urllib.parse.urlsplit(urllib.parse.urljoin(url, href))
            host = (dest.hostname or "").lower()
            if (dest.scheme == "https" and not dest.username and not dest.password
                and host and any(host == d or host.endswith("." + d) for d in SOCIAL)
                and dest.path not in ("", "/")):
                key = "declared_social:" + host + ":" + dest.path[:100]
                if key not in declared:
                    claim("website", key, {"url": dest.geturl(), "relationship": "linked_by_verified_company_page"}, ev, "html:a[href]")
                    declared.add(key)
    # Traverse only first-party, explicitly linked topical pages within a tight cap.
    plans = {"jobs": [], "public_activity": []}
    for url, parser, _, ev in pages:
        found = link_candidates(parser, url, homepage, seen)
        for topic in plans:
            plans[topic].extend(u for u in found[topic] if u not in plans[topic])
    max_pages = max(0, min(6, getattr(agent, "site_pages", 4)))
    priority = ([("jobs", u) for u in plans["jobs"][:3]] +
                [("public_activity", u) for u in plans["public_activity"][:3]])
    opened = 0
    planned = set(u for _, u in priority)
    while priority and opened < max_pages:
        topic, url = priority.pop(0)
        page = open_page(url)
        if page is None:
            continue
        opened += 1
        # If a fetched page itself displays a different exact org, it's unsafe
        # to attribute postings on that page to the parent company.
        numbers = orgs_in_visible(page[2])
        if numbers and (org not in numbers or len(numbers) > 1):
            out["errors"].append({"source": "website", "state": "ambiguous", "message": "Conflicting entity number on a first-party subpage"})
            continue
        # A news/careers index often contains links to the actual dated items.
        # Follow only explicitly linked same-origin pages, within the same cap.
        discovered = link_candidates(page[1], url, homepage, seen)[topic]
        follow = [(topic, u) for u in discovered if u not in planned]
        planned.update(u for _, u in follow)
        priority[:0] = follow[:2]
    for url, parser, _, ev in pages:
        numbers = orgs_in_visible(" ".join(parser.parts))
        if numbers and (org not in numbers or len(numbers) > 1):
            continue
        extract_document("", parser, org, (out.get("legal_identity") or {}).get("name") or "", url, ev, out, claim)
    # Use at most one feed explicitly advertised by an identity-verified page;
    # never guess feed URLs or scrape disallowed social platforms.
    feeds=[]
    for url, parser, _, ev in pages:
        for href in parser.feed_links:
            feed_url=urllib.parse.urljoin(url,href)
            if can_fetch(feed_url) and feed_url not in feeds:
                feeds.append(feed_url)
    if feeds and getattr(agent, 'site_pages', 4) > 0:
        feed_response=get('feed',feeds[0])
        if feed_response and isinstance(feed_response[0],str):
            extract_rss(feed_response[0],feeds[0],feed_response[1],org,out,claim)
    out["site_crawl"] = {"pages_fetched": len(pages), "identity_proof_url": proof[0],
                         "candidate_jobs_pages": len(plans["jobs"]), "candidate_news_pages": len(plans["public_activity"]),
                         "limited_crawl": True}


def extract_rss(xml_text: str, source_url: str, ev: dict, org: str, out: dict, claim) -> None:
    """Conservative first-party news feed extraction; exact-site proof prerequisite.

    Posts are attributed as a company-site publication, NOT independent coverage.
    Syndicated/external URLs and undated posts are withheld.
    """
    import email.utils
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        out["errors"].append({"source":"rss", "state":"ambiguous", "message":"Invalid RSS/Atom XML"})
        return
    def local(tag): return tag.rsplit('}',1)[-1]
    items = [el for el in root.iter() if local(el.tag) in ("item", "entry")][:12]
    for item in items:
        values={}
        for child in item:
            key=local(child.tag)
            if key=='link' and child.attrib.get('href'):
                values[key]=child.attrib['href']
            elif key in ('title','link','pubDate','published','updated') and child.text:
                values[key]=child.text.strip()
        published=valid_date(values.get('published') or values.get('updated'))
        if not published and values.get('pubDate'):
            try:
                published=email.utils.parsedate_to_datetime(values['pubDate']).date().isoformat()
                if not valid_date(published): published=None
            except (TypeError, ValueError, OverflowError):
                published=None
        url=values.get('link')
        title=values.get('title')
        if not (published and title and 3 <= len(title) <= 220 and url and same_origin(url, source_url)):
            continue
        key="site_feed_post:"+urllib.parse.urldefrag(url)[0].lower()
        if any(c['field']=='public_activity' and c['key']==key for c in out['claims']):
            continue
        story={"title":title,"published":published,"url":url,"source_type":"verified_company_feed_publication"}
        out['public_activity'].append(story)
        claim('public_activity',key,story,ev,'rss_or_atom:item',published)
    if out['public_activity']:
        out['availability']['public_activity']='available'
