# FjordTrace 0.3 engineering audit

## Implementation and tests

| Subsystem | Result | What is unverified |
|---|---|---|
| Input handling | 100/100 synthetic complete + 1,100 mocked complete | Builderr's exact starter-kit harness |
| Identity | BRREG exact ID and Mod-11; multi-entity website blocked | Real-world brand/group recall |
| Request budgets | Global count and deadlines; core reservations; per-family caps | Actual 1,100-company latency under live networking |
| Source security | HTTPS, pinned-IP TLS, public DNS, robots, throttle | Source-specific ToS, proxy compatibility and external operator policy |
| Finance | Exact company/date/numeric checks; historic periods; official PDF years | Full annual-report PDF/table extraction, live preview endpoint availability |
| Evidence | Content-addressed raw SQLite snapshots; selectors; independent integrity audit | Humans must still inspect whether text interpretation is semantically correct |
| Refresh | Stable keys, snapshots/history, idempotence, typed diffs | Exhaustive detection of job closures and news removal |
| Discovery | BRREG URLs, Wikidata candidates, contact proof, topical pages and RSS | Search API/provider bridge and dynamically rendered companies |
| Offline tests | 29 tests passed | Not proof of passing official scoring |
| External coverage | 100% synthetic fixture coverage | Real 100-company and hidden-pool recall unknown |

## Prior bugs corrected from 0.2

- Company website coverage no longer stops at homepage if an explicit first-party contact/legal link can establish identity.
- Freshness state no longer retires verified website or subunit claims after a partial/failed optional research attempt.
- Request allocation now accounts for categories, protecting independent sources from an uncapped hungry connector.
- Optional official PDF-copy-year metadata is distinguishable from numeric account values.
- Strict pinned-IP TLS client avoids DNS-rebinding transport vulnerability for arbitrary company websites.
- First-party RSS/Atom plus typed Organization/JobPosting/NewsArticle extraction improves potential external discovery without relying on fabricated source fields.
- Independent claim/hash/period auditing detects evidence-store corruption and mismatched website entity gates.
- Organisation number spelling variants (`organisation_number` and `organization_number`) are both parsed.
- Verified registry snapshot cache avoids unnecessary live entity calls, but invalid or undated records are rejected.
- A held-out gold evaluator can measure weighted company/fact recall, forbidden claims, and required improvements; unjudged facts are NOT treated as confirmed correct or incorrect.

## Open risks

Most likely limiting factor is **coverage recall**, not system architecture completeness. The agent does not have a commercial search API, valid LinkedIn/Indeed feeds, browser-rendered fallback, nor a verified PDF-table amount extraction pipeline. Those features could matter a lot, but are not safe to invent or add without live/source-rights testing. See `LIMITATIONS.md` and `SECURITY.md`.
