# FjordTrace 0.5 — evidence-graph company intelligence

## Current engineering validation

The v0.5 candidate builds on the live-tested v0.4 engineering release. Start with
[COVERAGE_WORK.md](COVERAGE_WORK.md) for current measured results and unresolved
competition gates. [RELEASE_VALIDATION.md](RELEASE_VALIDATION.md) records the
earlier v0.4 release. Official qualification and independently measured precision
or recall remain unproven.

Development since that release is documented in [COVERAGE_WORK.md](COVERAGE_WORK.md),
including measured gains and losses on the same live company samples. Optional
`--bulk-roles` downloads and streams the official roles archive; its immutable
gzip file must stay beside the database for the source audit. `--nav-jobs` performs
bounded official vacancy discovery and requires exact employer or registered
subunit-parent evidence. `--domain-candidates --crawl-web` tests one legal-name
domain hypothesis when no declared website exists; the fetched site must separately
prove the exact company number. These are experimental source paths, not evidence
of a qualifying score. Keep raw role/job sources local until retention and source
permissions are reviewed.

The standalone `--html` viewer can compare two companies while preserving source
links, reporting periods, currencies and units. Missing claims remain unknown;
amounts are never converted, ranked or filled with zero. NAV job comparisons also
keep the public posting and official employer-parent evidence links.

The CLI supervises a separate worker process, atomically publishes results,
recovers durable checkpoints at the deadline, and suppresses undurable claims
after database/finalization failures. Financials use the live `/regnskap/{orgnr}`
endpoint and distinguish legal-company accounts from consolidated group accounts.
Exact JSON locators, raw batch-response provenance, evidence tampering checks,
and explicit historical claims strengthen the evidence trail.

Optional `--groups` records official parent/subsidiary edges. `--bulk` is an alias
for `--registry-snapshot`; frozen CSV(.gz) requires acquisition metadata.
`--organisations`, `--expected-count` and `--run-id` support evaluator integration.
The downloaded starter validator is used without modification by
`scripts/check_starter_contract.py`.

The text below describes the original v0.3 design. Current release validation
and limitations take precedence over historical test counts and networking gaps.

**Competition-oriented prototype | independently audited offline | NOT an officially qualified or winning entry**

Build target: Norwegian organisation number → legally anchored company research → verifiable claims → evidence snapshots → durable change history → complete batch results. Python 3.12+, standard library only, no required LLM, $0 declared paid API fees. The 100-company fixtures are synthetic; they **are not Builderr's mandatory live smoke test**. Direct networking was unavailable in the build container.

## Run an evaluator-supplied batch in ONE command

```bash
python -m fjordtrace --input official-batch.jsonl --output out/profiles.jsonl --db out/evidence.sqlite3 --report out/report.json --html out/profiles.html --max-requests 2000 --time-budget 2400 --workers 12 --financials --filing-years --subunits --crawl-web --site-pages 4 --wikidata
```

The file (`JSONL`, JSON array/object, CSV, one number per text line) is supplied by Builderr. **Never replace it with a precomputed company list**. There is one terminal JSONL envelope per input row in input order, even if an entity is missing, blocked or failed. British `organisation_number`, Norwegian `organisasjonsnummer`, and American `organization_number` keys are supported. This run creates a persistent evidence DB and an interactive, responsive profile HTML viewer. Any flags may be removed if source access rights or a tight budget require it.

Before using company website crawling in production, set an honest descriptive `FJORDTRACE_USER_AGENT` containing an operator contact (and verify permitted robots, terms and licences for the intended access pattern). Never embed personal API credentials in code.

### Test everything offline

```bash
python -m unittest discover -s tests -v
python -m fjordtrace --input examples/synthetic-100.jsonl --output out/synthetic.jsonl --db out/synthetic.sqlite3 --report out/synthetic-report.json --html out/synthetic.html --fixture-dir fixtures --financials --crawl-web
python -m fjordtrace.audit --input examples/synthetic-100.jsonl --output out/synthetic.jsonl --db out/synthetic.sqlite3 --report out/synthetic-audit.json
```

The archive already includes an offline report and HTML output in `out/v03/`. This is NOT a real-world recall benchmark. Individual tests include a mocked-network 1,100-company stress test and budget enforcement.

### Quality gate with reviewed reference data

```bash
python -m fjordtrace.benchmark --gold evaluation/hand-reviewed.jsonl --results out/profiles.jsonl --report out/gold-scores.json
```

Gold requires independent review; `evaluation/gold-template.jsonl` describes the schema. Only validated changes with zero new material wrong-company claims and verified recall improvement should be promoted. This is explicitly **not** an estimate of the hidden Builderr score.

## Architecture

```mermaid
flowchart TD
   B[Builderr supplied batch] --> V[Organisation No. checksum + input order]
   V --> C[Official dated snapshot cache]
   C --> R[Bulk BRREG entity resolver]
   R --> I[Exact-org identity gate]
   I --> P[Budget / fairness planner]
   P --> L[Official roles + subunits]
   P --> F[Financial facts and PDF year metadata]
   P --> W[Official site / candidate resolution]
   W --> O[Robots and DNS-pinned TLS]
   O --> G[Homepage → contact exact-org proof]
   G --> S[First-party career/news/RSS targeted crawling]
   S --> E[JSON-LD / metadata, strict claim gate]
   L --> A[Claim/source integrity auditor]
   F --> A
   E --> A
   A --> D[(SQLite immutable snapshots + versioned claims)]
   D --> T[Typed refresh diffs]
   T --> X[One terminal envelope per input]
   X --> U[Responsive HTML evidence viewer]
```

### Why this engineering is deliberate

- **Exact legal anchoring:** a nine-digit, Mod-11 validated organisation number and exact BRREG `organisasjonsnummer` response, never company-name search alone. A Wikidata `P2333`→`P856` URL is a candidate only; it cannot itself support publication.
- **Budget protection:** official entity retrieval is reserved ahead of optional sources. Search-like calls, roles, site pages, PDF years and finances are subject to explicit global and per-family caps. Requests shared across 1,000–1,100 companies are prioritized deterministically, with no silent dropped envelopes.
- **Identity graph:** registry-listed website → uniquely visible matching number on first-party homepage/contact legal page → explicit same-origin dated source record → published claim. Multiple valid company numbers trigger abstention, not best-guess association.
- **Secure crawler:** HTTPS-only, same-origin redirect lock, public-IP DNS pinning and TLS hostname verification, per-host pacing, explicit robots permission checks, body size and document traversal caps, no social-platform scraping. Note: separate site terms still require review.
- **Layered extraction:** audited BRREG entity/role/subunit payloads; dated financial values with exact entity and reporting period; JSON-LD JobPosting/NewsArticle/Organization; optionally one verified first-party RSS/Atom feed. No arbitrary PDF number guesses, sentiment inference, or LLM-made financials.
- **Temporal model:** content-addressed snapshots + stable claim keys + activation/history + typed changes. Partial source failure must not cause a false removal. Rerunning unchanged fixtures is idempotent.
- **Inspectable evidence:** claim → selector → snapshot ID → source URL + timestamp + SHA256 → raw immutable SQLite bytes. Independent `fjordtrace.audit` can detect provenance corruption or a wrong-company external publication.
- **No complexity theater:** no vector DB, agent framework, model router or extra orchestration network traffic without evidence of net gain on a held-out corpus.

## Optional evidence-dated official bulk cache

A local file of official BRREG bulk records can save company-identity requests. Pass:

```bash
python -m fjordtrace --input official-batch.jsonl --output out/profiles.jsonl --registry-snapshot cache/official-entities.jsonl.gz
```

Each JSONL(.gz) cached entity record **must** have `organisasjonsnummer`, real `navn`, `_cache_retrieved_at` (timezone-aware), and `_cache_source_url` set to `https://data.brreg.no/enhetsregisteret/api/enheter/lastned`. Data without explicit attribution and retrieval date is deliberately rejected. The Builderr eligible-universe numbers-only list is NOT legal identity data. Store real archives only under documented rights and verified hashes. The source URL is of the official bulk endpoint, not an invented per-company request.

## Files

| File | Function |
|---|---|
| `fjordtrace/core.py` | Batch processor, official source adapters, evidence persistence, refresh |
| `fjordtrace/siteintel.py` | Identity-proved first-party crawler, JSON-LD, RSS |
| `fjordtrace/safe_transport.py` | Public-DNS-pinned TLS and strict redirects |
| `fjordtrace/registry_cache.py` | Provenance-gated dated bulk registry ingest |
| `fjordtrace/coverage.py` | Wikidata exact-identifier website candidate discovery |
| `fjordtrace/contract.py` | Canonical fact/evidence/synthesis projections |
| `fjordtrace/audit.py` | Offline independent evidence integrity checks |
| `fjordtrace/benchmark.py` | Gold-set coverage measurement and promotion gate |
| `fjordtrace/viewer.py` | Source-linked, responsive company viewer |
| `tests/` | Deterministic positive, adversarial, temporal and 1,100-scale tests |
| `LIMITATIONS.md` | Known qualification blockers |
| `SECURITY.md` | Source/transport/evidence threat model |
| `SUBMISSION.md` | Legitimate Builderr submission checklist |

## Data, models and cost

| Source | Scope | Legal/policy | Cost |
|---|---|---|---|
| BRREG Enhetsregisteret | entity, roles, subunits, bulk files | Norwegian Licence for Open Government Data (NLOD) 2.0 | no paid API |
| BRREG Regnskapsregisteret | optional numeric endpoint; annual-account PDF-year metadata | BRREG open-data API conditions, validate availability | no paid API required for the endpoints checked |
| Verified HTTPS first-party site | disclosed jobs, activity, contact and company statements | robots + specific domain terms; no blanket licence | no paid API |
| Wikidata `P2333`/`P856` | untrusted site candidates only | Wikidata CC0; WDQS usage restrictions | no paid API |

**No LLM/model is currently required or charged.** Declared external model/API cost is $0, excluding internet hosting, bandwidth, paid document access or professional licence review. No official-scale runtime or request pattern has been verified live. The selected flags and budget settings are *development hypotheses*, not an evaluator-certified configuration.

## Source and rules references

- [Builderr participant brief](https://builderr.ai/starter-briefs/signalpost.md)
- [Builderr technical evaluation contract](https://builderr.ai/docs/signalpost-evaluation-harness.md)
- [Builderr source policy](https://builderr.ai/starter-briefs/signalpost-sources.md)
- [BRREG Enhetsregisteret API](https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/index.html)
- [BRREG Regnskapsregisteret annual PDF API](https://data.brreg.no/regnskapsregisteret/regnskap/swagger-ui/swagger-ui/index.html?urls.primaryName=aarsregnskap)

**Status:** Production architecture candidates implemented and tested offline. Live 100-company required; exact evaluator shape, outbound permissions, real recall, published URL and remote Git commit remain unverified. Do not claim qualification or a guaranteed win.
