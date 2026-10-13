# Known blockers and falsifiable claims

## v0.4 status supersedes the historical baseline below

Networking is available on the Windows validation runner. A real seeded
100-company sample has completed with 100 outputs, 100 financial profiles,
2,475 numeric claims, and zero evidence/structural errors. The untouched
downloaded Builderr starter validator passes. This is local compatibility, not
official certification or a score. See RELEASE_VALIDATION.md for final results.

The decisive remaining gaps are independent human gold review, verified
jobs/news/site recall, validated scanned-PDF extraction, final source-specific
rights/privacy review, official cutoff/resource semantics, a remote repository
and an authorized submission with a reachable operator contact. Five inspected
annual-account PDFs lacked extractable text; no OCR figures were published.

The 100-company run has zero verified sites/jobs/news. No claim of winning,
qualification, independently measured precision or strong external recall is
warranted. The historical v0.3 findings below remain preserved for comparison.

## What was demonstrated

- Offline synthetic 100-company output count and claim/evidence referential integrity.
- 29 local regression/adversarial tests, including mocked 1,100-company budget test, partial refresh, site identity ambiguity, malicious DNS, financial period and tampering checks.
- One-command evaluator-batch input parsing; static responsive HTML evidence viewer; source snapshot SQLite history.
- Zero mandatory external LLM/API charges **in tests**.

## What was NOT demonstrated

1. **Live 100-company smoke test:** The code-execution container cannot resolve outbound Norwegian source hosts; attempts failed with DNS resolution errors. Synthetic fixtures are not an eligible substitute.
2. **Official evaluator compatibility:** The exact supplied starter-kit harness is not locally downloadable here. Our envelope follows the public text contract and competitor-compatible projections, not a certified Builderr schema.
3. **Winning/qualifying score:** No independent live recall, accuracy, company-match precision or pool-relative score exists for this build. The public pool is cumulative and cannot be reconstructed from synthetic tests.
4. **Live network safety and source policy:** TLS pinning/robots behaviours have unit tests but need live validation and destination-specific permissions. Some proxies may not support direct pinned sockets.
5. **Financial coverage:** the legacy numeric financial API may be unavailable. The newer official annual-account service provides PDF copies, but the program intentionally reports PDF availability, not unverified numeric extraction from scanned/layout-heavy PDFs. This likely lowers recall.
6. **Search and jobs coverage:** website discovery relies on official registry fields or permitted Wikidata candidate queries. Many company sites have no organisation number visible or use dynamic JavaScript. Crawling is static HTML with shallow targeted paths and optional RSS, not a browser-rendered crawl.
7. **Freshness:** reported evidence timestamps identify retrieval time, not necessarily the company's effective-date change. Disappearance of an unvisited job is not declared as a closure. A hidden evaluation cutoff must be verified before replaying official batches.
8. **Budget allocation:** default family caps are heuristic weights, not optimized against the actual hidden field distribution. No official runtime budget has been measured live.
9. **Repository submission:** local Git commit is verifiable, but no remote repository or submission email has been sent.

## Competition release gate

No-go for a winning claim until all are complete:
- A real, random 100-company smoke test with **one output per company** and zero invalid envelopes.
- Independently inspected claims from entities with similar names, group brands, parent/subsidiary relationships and ambiguous websites; zero material wrong-company publications.
- Same-version evidence snapshots, hash integrity, reporting dates and no fabricated financial figures.
- 1,000–1,100 unknown-company input run within actual evaluator resource/time constraints, not just simulated limits.
- Proven coverage improvements over v0.2 on held-out hand-reviewed companies, with no precision drop.
- Clean Python 3.12 environment test using only repository files, and exact Builderr starter-kit integration.
- Valid source licences, site terms, contact UA, no personal private scoring keys.
- Public repo link + full commit SHA + live smoke report + operator contact and declared cost.

No public score estimate is warranted until these pass. The main engineering bottleneck is **verified external recall** rather than test count or agent framework sophistication.
