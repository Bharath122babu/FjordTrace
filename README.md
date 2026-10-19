# FjordTrace

**Norwegian company research with traceable evidence.**

Give FjordTrace a Norwegian organisation number or a batch of numbers. It gathers
company facts from public sources, checks company identity, and produces profiles
with source links, retrieval dates and retained evidence.

Built with **Python 3.12+**, the standard library and SQLite. No LLM is required.

## What it does

- Collects legal identity, registered roles, workplaces and available financial figures from BRREG.
- Discovers website candidates and publishes website facts only after exact organisation-number verification.
- Optionally finds active NAV vacancies with exact employer or official subunit-parent evidence.
- Preserves immutable source snapshots and claim history so updates can be inspected.
- Generates a searchable HTML viewer with pagination and two-company comparison.
- Returns one result per input row, including missing, blocked, ambiguous and failed results.

## Quick start

From the repository folder, install into a Python 3.12+ virtual environment:

```text
python -m venv .venv
```

Activate it using `.venv\Scripts\Activate.ps1` on PowerShell, or
`source .venv/bin/activate` on macOS/Linux. Then install and verify:

```text
python -m pip install .
python scripts/verify_release.py
```

The verification command runs the regression suite and a complete offline
100-company synthetic batch, then checks its retained evidence. It does not
contact company sources or estimate a competition score.

### Try the offline demo

```text
python -m fjordtrace --input examples/synthetic-100.jsonl --output out/demo/profiles.jsonl --db out/demo/evidence.sqlite3 --report out/demo/run.json --html out/demo/profiles.html --fixture-dir fixtures --financials --crawl-web
```

Open `out/demo/profiles.html` in your browser. These companies and facts are
synthetic fixtures, not a live research benchmark.

### Research a live batch

Create `companies.txt` with one organisation number per line, or supply a JSONL,
JSON or CSV input file. JSON keys include `organization_number`,
`organisation_number` and `organisasjonsnummer`.

```text
python -m fjordtrace --input companies.txt --output out/live/profiles.jsonl --db out/live/evidence.sqlite3 --report out/live/run.json --html out/live/profiles.html --max-requests 2000 --time-budget 2400 --workers 12 --financials --subunits --crawl-web --domain-candidates --wikidata --nav-jobs --nav-days 7 --bulk-roles
```

This configuration uses a 40-minute budget and up to 2,000 request reservations.
Optional sources share that budget; unavailable facts remain unavailable. For
competition runs, use the organizer-supplied input and resource settings.

| Output | Contents |
|---|---|
| `profiles.jsonl` | Company results, claims, availability and evidence references |
| `evidence.sqlite3` | Retained source bytes, claims and change history |
| `run.json` | Completion, request usage, timing and errors |
| `profiles.html` | Searchable company profiles, citations and comparison |
| `source-archives/` | Original roles archive, when bulk acquisition is used |

Keep `source-archives/` beside the database: auditing bulk-role evidence requires
its original compressed archive. Reuse the database to retain history across runs.

### Audit the result

```text
python -m fjordtrace.audit --input companies.txt --output out/live/profiles.jsonl --db out/live/evidence.sqlite3 --report out/live/audit.json
```

The audit checks envelopes, evidence hashes, exact JSON locators and selected
claim semantics, including canonical legal identity and financial source cells.
It is an automated integrity check, not independent factual certification.

## Evidence and company identity

```mermaid
flowchart LR
    A[Input company numbers] --> B[Official registry identity]
    B --> C[Budgeted source collection]
    C --> D[Company and evidence checks]
    D --> E[(SQLite snapshots and history)]
    E --> F[JSONL profiles]
    F --> G[HTML search and comparison]
```

Each published claim carries its source URL, retrieval timestamp, snapshot ID,
content hash and extraction selector. Reporting periods accompany financial
figures. Financial extraction separates legal-company accounts from consolidated
accounts. Missing amounts are never filled with zero.

Company names and guessed domains only produce candidates. Website publication
requires a uniquely visible matching organisation number. Uncertain matches are
withheld. Crawling uses HTTPS, robots checks, public-IP DNS pinning, bounded
responses and restricted redirects. Review source-specific terms before hosting
or redistributing collected evidence.

## Measured engineering results

| Check | Observed result |
|---|---|
| Current offline verification | 81 tests pass; 100 synthetic profiles; 1,600 claims; zero audit errors |
| Retained live 100-company run | 100/100 results; 459 request reservations; 168.515 seconds |
| Retained live 1,500-company run | 1,500/1,500 results; 2,000 reservations; 975.109 seconds |
| Larger run coverage | 1,174 financial profiles; 1,499 registered-role profiles; 15 verified websites; two jobs; six publications |
| Strengthened audit of retained live outputs | Zero errors on 3,810 and 47,730 claims respectively |
| Models and paid API fees | No model calls; $0 paid API fees in measured runs, excluding infrastructure and bandwidth |

Live runs were collected with earlier pinned v0.5 checkpoints. The current
purpose-field citation correction and stricter identity audit are documented in
[COVERAGE_WORK.md](COVERAGE_WORK.md); the retained outputs were reaudited, not
recrawled. See [v0.5 validation](RELEASE_VALIDATION_V05.md) and the
[verification receipts](evaluation/reports/) for source commits and scope.

**Status:** tested engineering prototype. External website/job/publication coverage
is sparse. Independent factual review and an official competition score remain
unavailable. The roughly 50 MB full-scale HTML report has pagination, but low-end
phone loading performance is unmeasured. Scanned-PDF financial extraction is not
validated. Passing tests does not establish that every fact is correct or that a
project qualifies for a prize.

## Source options

Run `python -m fjordtrace --help` for the complete interface.

| Option | Purpose |
|---|---|
| `--financials` | Exact-company financial figures with reporting periods |
| `--subunits` | Registered workplaces with exact parent identity |
| `--bulk-roles` | Acquire the official roles archive once for a larger batch |
| `--crawl-web` | Verify company identity and inspect first-party pages |
| `--wikidata` | Discover candidate homepages using exact organisation identifiers |
| `--domain-candidates` | Test one legal-name domain hypothesis; separate proof remains mandatory |
| `--nav-jobs --nav-days 7` | Bounded recent vacancy discovery; partial scans do not prove absence |
| `--groups` | Official parent/subsidiary relationships |
| `--filing-years` | PDF availability metadata, not OCR-derived figures |
| `--registry-snapshot PATH` | Use a dated, attributed official registry cache |

Registry cache entries require acquisition metadata and an official source URL;
a numbers-only company universe cannot substitute for legal identity evidence.
For live crawling, configure an honest `FJORDTRACE_USER_AGENT` with a real operator
contact. NAV's experimental public-feed token is acquired at runtime; optional
credentials belong in environment variables. Keep raw role/job evidence local
until its retention and publication requirements have been reviewed.

## Project map

| Path | Role |
|---|---|
| `fjordtrace/core.py` | Research adapters, batch processing and persistence |
| `fjordtrace/runtime.py` | Deadline supervision and durable output recovery |
| `fjordtrace/siteintel.py` | Verified website, jobs and activity extraction |
| `fjordtrace/nav_jobs.py` | Official vacancy discovery and employer verification |
| `fjordtrace/roles_archive.py` | Bounded archive acquisition and provenance |
| `fjordtrace/audit.py` | Evidence and selected claim-semantic checks |
| `fjordtrace/viewer.py` | Search, pagination and comparison |
| `tests/` | Regression, adversarial, identity and refresh checks |
| `SECURITY.md` | Transport, source and evidence security model |
| `SUBMISSION.md` | Original Builderr submission requirements and pending items |

## Background and licensing

FjordTrace originated as an entry candidate for
[Builderr's Signalpost company research challenge](https://www.builderr.ai/challenges/signalpost).
No official submission or qualification is claimed. A different hackathon may
require new work, sponsor integrations and disclosure of this existing codebase.

Code is licensed under the [MIT License](LICENSE). Collected source data retains
its own licensing and usage conditions; the code license does not grant rights
to redistribute all evidence. Official references:
[BRREG documentation](https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/index.html),
[Builderr evaluation contract](https://www.builderr.ai/docs/signalpost-evaluation-harness.md)
and [source policy](https://www.builderr.ai/starter-briefs/signalpost-sources.md).
