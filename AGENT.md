# Agent policy v0.1

**End goal:** maximize exact-entity, evidence-backed company facts without wrong-company publication. The agent never publishes financial values from an unverified identity or undated accounting period.

## Publication gates

1. Input must pass a Norwegian Mod-11 organisation-number checksum.
2. Official legal-register response must itself identify the exact requested organisation number; otherwise withhold all claims.
3. The official registry's `hjemmeside` field can support a website pointer. Page-extracted jobs and news require the same organisation number explicitly stated in the downloaded page content **and** in each individual posting's `hiringOrganization.identifier` or article's `publisher.identifier`.
4. Financial API records must individually match the same organisation number and have a valid `YYYY-MM-DD` reporting period; otherwise withhold all numeric results.
5. Claim records must include a source URL, snapshot content hash, UTC retrieval timestamp and source selector; reporting-period data must include a period.
6. Missing/blocked/ambiguous/failed are distinct states. Never manufacture zero or omit a requested input row.
7. Raw snapshot bytes are content-addressed, and historical revisions are retained in SQLite. Source refresh errors never remove previously supported records. Special case: official registry HTTP 410 leads to erasure as required by the source provider.
8. No broad search, fake citation, hidden API key, model-led identity selection, or disallowed social-platform scraping.

## Deliberately excluded from v0.1

Automated search-result identity joins, arbitrary domain crawling, prohibited platform scraping, PDF number extraction without table validation, generative unsupported summaries, paid LLM calls, large-scale distributed work queues and automatic self-editing strategies.

## Evaluation priorities

Zero material wrong-company publications > source-backed factual precision > correct source dates > new field coverage > refresh correctness > throughput/cost. The synthetic smoke report measures **engineering shape only**, not judged factual accuracy or recall.
