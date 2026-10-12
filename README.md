# FjordTrace 0.1 — Norwegian company research agent

**Status: reproducible early prototype, NOT an official submitted or qualified Builderr entry.** The supplied 100-company test is **synthetic offline**. It verifies 100 terminal envelopes, identity rejection and refresh behavior, not live recall or compliance with an undisclosed evaluator schema. No repository is published by this artifact.

## Single run command (Python 3.12+, no packages to install)

```bash
python -m fjordtrace --input official-batch.jsonl --output out/profiles.jsonl --db out/evidence.sqlite3 --report out/run-report.json --html out/profiles.html --max-requests 2000 --time-budget 2400
```

Run from the repository root. The input file is **provided by Builderr**, not a built-in company list. Read the provided file in JSONL with `{"organisasjonsnummer":"900000006"}`, plain text one number per line, CSV, or a JSON array. Output JSONL retains input order and produces **exactly one envelope for every input item**. All unresolvable sources are explicit states; no missing financial figures are represented as zero.

### Run the contained, synthetic 100-company smoke test

```bash
python -m fjordtrace --input examples/synthetic-100.jsonl --output out/synthetic-profiles.jsonl --report out/synthetic-report.json --db out/synthetic-evidence.sqlite3 --fixture-dir fixtures --financials --crawl-web --html out/synthetic-profiles.html
```

Synthetic fixture organisation numbers, amounts, pages, and profiles are invented **for tests** and must never be represented as live Norwegian company facts or sent as a live smoke test. Open the generated HTML file in any browser.

Tests (zero dependencies):

```bash
python -m unittest discover -s tests -v
```

### Optional coverage / request tradeoff

`--financials` calls the **old preview** `/regnskapsregisteret/regnskap?orgNummer=...` API to extract **only numeric fields** whose source contains the **same organisation number and a full period-end date**. This API could disappear; missing or mismatched data is not published.

`--crawl-web` checks the registered `hjemmeside` domain for a permitted homepage and requires an exact organisation-number match **inside page content and inside the specific JSON-LD item publisher/hiring-organisation identifier** before publishing company-owned jobs/news. It does not scrape LinkedIn, Meta, Glassdoor, Google or other platforms. No blind search/automatic brand linking. The default disables external website crawling to minimize wrong-company attribution.

`--no-roles` skips per-company public roles lookup. Defaults: entity lookup + roles per organisation number. Extra optional sources may exceed 2,000 requests across 1,000 companies. The request ceiling is global and never exceeded voluntarily, but the resulting coverage will suffer when it is reached. Lower the enabled adapters or supply approved local official registry snapshots in future revisions.

### Zero-dependency install

No install step is needed: use Python 3.12+ from the clone root. Alternatively `python -m pip install .` installs the CLI using a pinned setuptools build requirement; this requires package download unless available on the clean machine. **The first command above requires no package installation.**

## Evidence and data contract

An output envelope includes: `organization_number`, `status`, `legal_identity`, `annual_accounts`, `leadership`, `workplaces`, `website`, `jobs`, `public_activity`, `claims`, `evidence`, `source_snapshots`, `availability`, `refresh`, `summary`, `errors`, and `request_count`. States are `available`, `not_available`, `blocked`, `not_applicable`, `ambiguous`, `failed`. Each published claim references an immutable source snapshot (source URL, exact hash, retrieval timestamp, selector and reporting period where relevant).

SQLite tables: `snapshots` (content addressed; immutable), `claims` (versioned by value, current flag, first/last observation), and `change_log` (typed changes and references). Repeating an identical fixture response produces no new changes. An error on source refresh preserves previously stored evidence. The emitted latest *profile* can be incomplete while historical verified claims remain queryable in SQLite.

**Important limitations:** The legal-register `sisteInnsendteAarsregnskap` year is not a financial result. Workplace locations currently include only the registered address, not branch/subunit discovery. Financial history only extends to results actually observed from the optional API (it does not discover all annual PDFs). Jobs and activities require JSON-LD on the verified registry-listed homepage. No paid API/model is needed. No official runtime load test, 411,160-universe audit, browser UX judge feedback, or 100-real-company smoke test has been performed here.

## Security/rights

- Official Norwegian entity and role API: NLOD 2.0: https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/index.html
- Older accounts API: https://data.brreg.no/regnskapsregisteret/regnskap/swagger-ui/index.html ; **preview**, may be removed without notice.
- JSON-LD website crawl: only homepage specifically listed in official registry; HTTPS only, same-host redirects, robots.txt gate, HTTP size cap, DNS public-IP check, content body must contain exact organisation number. Never scrape restricted platforms or silently infer association from company-name similarity. DNS rebinding TOCTOU protection and nuanced site licence review still need hardening before unrestricted operation.
- Public-site crawling must respect applicable terms, rate limits, deletion requests and copyright. Verify permissions for each destination before broader use.
- No secrets, models, paid third-party services, remote execution or telemetry.
- CLI processes only supplied file paths; URLs never come from batch input. Per-request timeout defaults to 5s.
- BRREG entity HTTP 410 triggers deletion of its saved snapshots and claim history. This prototype still requires privacy/legal review, retention scheduling and robust deletion testing before regulated production deployment.

## Operational costs

Current implementation has **$0 declared paid model/external API charges** per run; this excludes hosting, bandwidth and machine costs. Resource ceilings: 2,000 outbound requests, 2,400 seconds default. An actual official 1,000–1,100 company run may deliver much less coverage without an approved official registry snapshot. Run reports include request totals, time, status distribution. These are **not** official scores.

## Submission checklist (NOT YET COMPLETE)

- [x] One-command batch runner; no secrets, no dependencies at runtime
- [x] One envelope per input, verified by synthetic 100-company regression test
- [x] Claim-level evidence, exact-org identity policy, typed refresh journal
- [x] Browser-readable responsive profiles
- [ ] Real 100-company smoke test using permitted live sources
- [ ] Verify exact official runner schema against Builderr starter kit
- [ ] Benchmark official-sized batch and source budgets under actual evaluator conditions
- [ ] Public Git repository URL and remote commit hash
- [ ] Contact details and submitted email

## Submission details to fill

Agent name: FjordTrace 0.1  
Models: None  
External APIs: Brønnøysundregistrene entity/roles; optional preview Regnskapsregisteret  
Licence: Agent code MIT (see LICENSE), official source data NLOD 2.0, sites subject to their terms  
Paid API cost/batch: $0 declared; compute/network costs not included  
Repo URL and exact published commit: **not available until you publish it**  
Contact: **supply your own**
