# FjordTrace publication policy v0.3

Official NAV vacancies may be attributed without website proof when their employer
identifier matches the legal entity exactly, or when a fetched official BRREG
subunit record proves that exact workplace's parent. Preserve both identifiers,
label the registered-subunit relationship and cite both sources. Legal-name
matching alone only selects candidate details to fetch; it never supports a job.

1. The caller-supplied Norwegian nine-digit organisation number is the only stable entity key; checksum and exact official response must pass before publishing legal facts.
2. Official bulk-cache records require actual BRREG content, exact number, source URL and an explicit retrieval timestamp. The 411,160 eligible company numbers list alone cannot support legal claims.
3. External site discovery from a registry URL, Wikidata P2333/P856 mapping, an exact-employer NAV homepage or the optional single legal-name domain hypothesis is candidate generation. NAV links and hypotheses are never registry-declared sites or source facts. External facts require independently visible unique exact organisation number on a company-owned page, never just matching names. More than one distinct valid Norwegian organisation number on the proof page → ambiguous.
4. Re-fetch the permitted underlying source. Record snapshot hash, requested/final URL, retrieval timestamp, selector, exact entity match and reporting period where relevant. No search snippet, model answer, or candidate link is standalone evidence.
5. Financial amounts must come from an official exact-company dated filing, be finite numeric values and retain the reported currency/unit. Missing amounts remain missing. PDF link availability is not an amount.
6. Use source-specific, typed extractors. Website statements are self-described, not independent reviews. Social links are website-declared only. Jobs/publications require dated, same-origin, company-attributed source records. No scraping prohibited platforms.
7. Respect HTTPS, pinned public DNS, TLS hostname verification, robots, same-origin redirects, size/time/request caps, and independent website terms/licences.
8. Publish all input entities, including missing/failed ones. Never substitute another company to improve recall.
9. Preserve immutable evidence and prior facts through source outages. Close/retire only when a field family was completely observed and the missing field genuinely absent; do not infer closure from a 404 for one optional link or a missing partial subunit page.
10. Promotion rule: the challenger must demonstrate more verified recall on held-out hand-reviewed companies with zero new material wrong-company facts, preserved evidence integrity, and operational cost below the evaluator caps. Avoid hidden-data or live self-modifying production changes.
