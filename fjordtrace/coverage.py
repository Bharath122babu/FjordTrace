"""Explicitly permitted candidate discovery only. None of this is publication evidence."""
from __future__ import annotations
import json
import urllib.parse
import re
import unicodedata
from .core import Fetcher, NetworkError, REG, valid_org

WD = "https://query.wikidata.org/sparql"


def legal_name_domain_candidate(name: object) -> dict | None:
    """One bounded .no hypothesis; never legal identity or publication evidence.

    Derived only after the exact official legal record was fetched. Brand names,
    generic words and misleading domains will fail the separate website gate.
    """
    if not isinstance(name, str):
        return None
    name = re.sub(r'\s+(?:AS|ASA|ANS|DA|ENK)$', '', name.strip(), flags=re.I)
    name = name.casefold().replace('æ','ae').replace('ø','o').replace('å','a')
    name = ''.join(c for c in unicodedata.normalize('NFKD',name) if not unicodedata.combining(c))
    # Punctuation is not interpreted as URL syntax. Unsupported alphabets abstain.
    if not re.fullmatch(r'[a-z0-9 &.\-]+',name):
        return None
    label = re.sub(r'[^a-z0-9]','',name)
    if not 4 <= len(label) <= 63 or label.isdigit():
        return None
    return {'url':'https://'+label+'.no/', 'discovery_method':'legal_name_domain_hypothesis',
            'publication_evidence':False}


def source_caps(fetcher: Fetcher, orgs: list[str], extra: int, *, financials: bool,
                roles: bool, subunits: bool, crawl_web: bool, site_pages: int,
                filing_years: bool, groups: bool, domain_candidates: bool = False) -> dict[str, int]:
    """Reserve broad financial coverage and bound website spend by actual demand.

    This is an explicit coverage tradeoff: finance gets up to 60% of remaining
    requests; sites up to 25%; the remainder protects other enabled sources.
    No score or optimal family weighting is assumed.
    """
    targets = {o for o in orgs if valid_org(o)}
    sites = 0
    for org in targets:
        response = fetcher.prefetched.get(org)
        if response is None:
            sites += 1  # Unknown legal record: conservatively reserve a candidate.
            continue
        try:
            entity = json.loads(response.body)
            if (entity.get("hjemmeside") or org in fetcher.prefetched_site_candidates
                or domain_candidates and legal_name_domain_candidate(entity.get('navn'))):
                sites += 1
        except (ValueError, TypeError, AttributeError):
            sites += 1
    caps = {}
    if financials:
        caps["finance"] = min(len(targets), int(extra * .60))
    if crawl_web:
        caps["site"] = min(sites * (4 + site_pages), int(extra * .25))
    remaining = max(0, extra - sum(caps.values()))
    missing_roles = len(targets - fetcher.prefetched_roles.keys())
    weights = {k: w for k, enabled, w in [
        ("roles", roles and missing_roles > 0, 4), ("subunits", subunits, 1),
        ("filing_years", filing_years, 1), ("group", groups, 1)] if enabled}
    demand={kind:missing_roles if kind=='roles' else len(targets) for kind in weights}
    allocated={kind:0 for kind in weights}
    while remaining:
        active={kind:weight for kind,weight in weights.items() if allocated[kind]<demand[kind]}
        if not active:break
        total=sum(active.values());spent=0
        for kind,weight in active.items():
            take=min(demand[kind]-allocated[kind],remaining*weight//total)
            allocated[kind]+=take;spent+=take
        if not spent:
            # Resolve indivisible final slots deterministically, without overspend.
            for kind in active:
                if spent==remaining:break
                allocated[kind]+=1;spent+=1
        remaining-=spent
    caps.update(allocated)
    if roles and not missing_roles:
        caps["roles"] = 0
    return caps


def research_priority(fetcher, org, crawl_web):
    """Try declared/discovered URLs before speculative hypotheses; output order stays fixed."""
    if not crawl_web:return 0
    if org in fetcher.prefetched_site_candidates:return 0
    response=fetcher.prefetched.get(org)
    if response:
        try:
            value=json.loads(response.body).get('hjemmeside')
            if isinstance(value,str) and value.strip():return 0
        except (ValueError,TypeError,AttributeError):pass
    return 1

def wikidata_website_candidates(fetcher: Fetcher, orgs: list[str], chunk_size: int = 80) -> dict[str, dict]:
    """Exact P2333 org identifier -> P856 website; candidates require separate proof.

    Wikimedia Query Service is a best-effort public SPARQL endpoint; respectful
    budgets and an identifiable User-Agent are required. This may be blocked.
    """
    result = {}
    targets = [s for s in dict.fromkeys(orgs) if valid_org(s) and s not in fetcher.prefetched_site_candidates]
    for start in range(0, len(targets), chunk_size):
        segment = targets[start:start + chunk_size]
        values = " ".join('"' + s + '"' for s in segment)
        query = ("SELECT ?orgnr ?website WHERE { VALUES ?orgnr { " + values +
                 " } ?item <http://www.wikidata.org/prop/direct/P2333> ?orgnr . "
                 "?item <http://www.wikidata.org/prop/direct/P856> ?website . }")
        url = WD + "?" + urllib.parse.urlencode({"query": query, "format": "json"})
        try:
            res = fetcher.get(url, "_wikidata_batch", "wikidata_batch")
            obj = json.loads(res.body)
            candidates = {}
            for binding in obj.get("results", {}).get("bindings", []):
                org = binding.get("orgnr", {}).get("value", "")
                website = binding.get("website", {}).get("value", "")
                if org not in segment or not isinstance(website, str):
                    continue
                p = urllib.parse.urlsplit(website)
                if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None, 443):
                    continue
                candidates.setdefault(org, set()).add(website)
            # Ambiguous multiple Wikidata sites: do not pick an arbitrary one.
            for org, websites in candidates.items():
                if len(websites) == 1:
                    result[org] = {"url": next(iter(websites)), "retrieved_at": res.retrieved_at,
                                   "discovery_url": res.url, "discovery_method": "wikidata_P2333_P856_candidate"}
        except NetworkError as exc:
            if "HTTP 429" in str(exc):
                # Respect server backpressure; do not spend a request per chunk.
                break
            continue
        except (ValueError, TypeError):
            continue
    fetcher.prefetched_site_candidates.update(result)
    return result
