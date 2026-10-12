# FjordTrace v0.2 — Norwegian company intelligence

**Status: tested competition-oriented prototype, NOT an official Builderr submission, qualification, or winning score.** This repository contains **synthetic** fixtures and offline tests. Live third-party APIs were unavailable in the build environment; therefore no live 100-company smoke test or real recall measurement is claimed.

## One command to run (Python >=3.12; no external Python packages)

From repository root, with the **evaluator-supplied input file**:

```bash
python -m fjordtrace --input official-batch.jsonl --output out/profiles.jsonl --report out/report.json --db out/evidence.sqlite3 --html out/profiles.html --max-requests 2000 --time-budget 2400 --workers 12 --financials --subunits --crawl-web --wikidata
```

The agent reads the supplied batch (JSONL, JSON array, object wrapping `companies`/`organisations`, CSV or one organisation number per text line). It never selects its own official companies. Each input record gets **exactly one terminal envelope**. It uses nine-digit Norwegian organisation numbers, validated with the Mod-11 checksum.

If you need a low-risk baseline with fewer network requests, omit optional `--financials --subunits --crawl-web --wikidata`. `--no-roles` disables roles, `--no-batch-registry` disables the batched BRREG identity lookup. No API key is required, and no LLM is used. Set outbound `User-Agent` contact appropriately for the live evaluator; the demo UA is not a personal contact.

**CAUTION:** The official evaluator's exact command interface must be compared with Builderr's downloaded starter kit on a network-connected machine. The program currently follows the public written contract, plus relevant `organisation_number`, `run`, `claims`, `evidence`, `changes`, `operations`, `canonical_facts`, `canonical_profile`, `synthesis` projections seen in public repositories. Schema parity has **not** been certified by Builderr.

## Offline smoke test (only synthetic)

```bash
python -m fjordtrace --input examples/synthetic-100.jsonl --output out/synthetic-v02.jsonl --db out/synthetic-v02.sqlite3 --report out/synthetic-v02-report.json --html out/synthetic-v02.html --fixture-dir fixtures --financials --crawl-web
python -m unittest discover -s tests -v
```

The report has 100/100 emitted envelopes using fictional organisation numbers and fictional financial data. It is **not** the required live 100-company competition test. The additional 1,100-company stress test simulates a 2,000-request budget with mock official API responses. A separate 1,100-company registry prefetch test demonstrates 11 mock batch requests when official multi-organisation search returns the requested entities. These are performance *logic* proofs, not internet latency tests.

## Implementation

1. **Primary identity:** official BRREG multi-company search (100 org numbers/request, fallback per company) gives legal identity, official role endpoints give named roles; Mod-11 and exact response identity required. Reserve capacity for all uncached entity lookups before optional requests.
2. **Financials:** legacy official key-figures endpoint is optional and unstable. Published keys come only from documented schema paths with an exact organisation number, ISO-8601 period end, numeric finite value, and recorded currency (never assume NOK). Reject conflicting submissions of the same period.
3. **Workplaces:** registered address plus optional BRREG subunits query; every subunit must explicitly identify the requested parent and a valid independent subunit organisation number. Partial results are clearly flagged.
4. **Web identity:** use registry-declared URLs or optional Wikidata `P2333`→`P856` website *candidates*. Wikidata and search results are never claim evidence. A website must show the exact organisation number in visible text before any independently sourced claim is published. Explicitly identity-matched JobPosting/NewsArticle JSON-LD, declared social links and generic on-domain contact email are supported; no restricted-platform scraping.
5. **Provenance:** content-addressed source snapshots, claim selectors, URLs, retrieval times, periods, and claim/evidence IDs. Derived canonical facts and synthesis cannot add raw facts.
6. **Refresh:** SQLite tracks active and historical claims, immutable snapshots, typed change events and removal observations. Failed refreshes do not retire prior facts. Entity erasure signal purges stored records when established by official response.
7. **Bounded runtime:** one output per input (even invalid/failed), 2,000 global request cap by default, 2,400-second budget, bounded worker pool, per-request timeouts, mock stress tests.

### Output artifact structure

For each org: `organisation_number`, `organization_number`, `identity_anchor`, `legal_identity`, `annual_accounts`, `leadership`, `workplaces`, `website`, `website_identity`, `jobs`, `public_activity`, `claims`, `evidence`, `source_snapshots`, `availability`, `refresh`, `changes`, `run`, `operations`, `canonical_facts`, `canonical_profile`, `synthesis`, `errors`. Legal source fields remain traceable; an unknown fact stays unavailable, never numeric zero.

### Externally accessed source rights

| Connector | Role | Licence/policy | Notes |
|---|---|---|---|
| `data.brreg.no/enhetsregisteret/api` | authoritative legal identity, roles, subunits | NLOD 2.0 | Official docs: https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/index.html |
| `data.brreg.no/regnskapsregisteret/regnskap` | dated key financial results | NLOD 2.0, preview API | Official spec: https://raw.githubusercontent.com/brreg/regnskapsregister-api/main/src/main/resources/specification/regnskapsregister.json — archived/unmaintained, treat failures as unknown |
| `query.wikidata.org/sparql` | exact-org website **candidate discovery only** | Wikimedia service policy; Wikidata CC0 | P2333 + P856 only; source links do not establish legal identity of website |
| BRREG-listed or Wikidata-suggested HTTPS company-owned site | independently verified first-party jobs/news/contact | domain-specific robots / site rights | Only homepage with visible matching organisation number; no third-party scraping |

**No paid models, search APIs, user account credentials or secrets are used.** Declared third-party usage charges: $0; hosting, outbound bandwidth, possible paid access to company reports and compliance review are excluded. A real full-run cost/runtime report is still required.

## Auditing and limitations

- [AUDIT.md](AUDIT.md) — precise score-critical findings, corrections and open problems
- [EVAL.md](EVAL.md) — evidence tests and development/validation limits
- [AGENT.md](AGENT.md) — legal-entity matching, source-rights, abstention policy
- [SUBMISSION.md](SUBMISSION.md) — steps still needed to create a genuinely eligible entry
- [out/synthetic-v02-report.json](out/synthetic-v02-report.json) — offline 100-company smoke report

Known gaps: no externally verified live recall, no confirmed exact Builderr starter-kit schema, no authorised job-feed client, no full-page site traversal, no robust annual-account PDF extraction, no safe DNS pinning for remote site fetches, no robust source-specific throttling, no commercial source licence agreements, no official evaluator validation, no remote GitHub repository. **These gaps can prevent qualification despite passing unit tests.** Website crawl and Wikidata are optional and should not be enabled for official scoring until your own network/source-rights tests succeed.
