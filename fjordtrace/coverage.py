"""Explicitly permitted candidate discovery only. None of this is publication evidence."""
from __future__ import annotations
import json
import urllib.parse
from .core import Fetcher, NetworkError, REG, valid_org

WD = "https://query.wikidata.org/sparql"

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
        except (NetworkError, ValueError, TypeError):
            continue
    fetcher.prefetched_site_candidates.update(result)
    return result
