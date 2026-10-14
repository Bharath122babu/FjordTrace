# FjordTrace v0.5 engineering validation

Validated 15 October 2026, Asia/Calcutta, on Windows and Python 3.12.10.
Runnable source: `23ff5f143577a78a7f5ad958eed74f7b6613217b`.
The research engine is unchanged from the 1,500-company run's pinned checkpoint
`b0895abef8ff1cf81c8c5c7c47794c940d521542`; later changes paginate the viewer.

**Engineering checks pass. Official qualification and a score above 65 remain
unproven. No official submission or independent factual certification exists.**

| Check | Actual result |
|---|---|
| Clean clone, empty venv, declared install | Pass; installed v0.5.0 imported from site-packages |
| Regression/adversarial tests | 79 passing |
| Synthetic integrity regression | 100 outputs, 1,600 claims, zero audit errors |
| Fresh live 100 smoke | 100/100, 459 reservations, 168.515 seconds, no fallback rows |
| Smoke coverage | 100 financial profiles, three verified sites, one NAV job |
| Live scale workload | 1,500/1,500, 2,000 reservations, 975.109 seconds, no fallback rows |
| Scale facts | 1,174 financial profiles, 1,499 registered-role profiles, 15 verified sites, two jobs, six publications, 290 subunit claims |
| Untouched public starter validator | Pass on both live batches |
| Source-integrity audit | Zero errors on 3,810 smoke claims and 47,730 scale claims |
| Full viewer browser QA | 1,500 profiles reachable in 75 pages; exact search and comparison work; desktop/mobile checked |
| Paid source/model API fees | $0; no LLM calls; bandwidth/infrastructure/human review excluded |

These are local configured workloads, not the private checked company collection.
The 1,500 sample includes the earlier 1,200 companies and 300 new uniformly sampled
companies, then a deterministic shuffle. See `evaluation/live-1500.sampling.json`.
Request reservations conservatively include redirects and some pre-HTTP failures.
Official resource definitions, cutoff and permitted cached-source semantics have
not been supplied. Registered-role counts include professional service roles;
they are not a count of verified CEOs.

## Reproduce

Install with `python -m pip install .` in an empty Python 3.12+ virtual environment.
Run `python scripts/verify_release.py` for the offline verification.

For an evaluator-provided batch, use:

```text
python -m fjordtrace --input official-batch.jsonl --output out/profiles.jsonl --db out/evidence.sqlite3 --report out/run.json --html out/profiles.html --max-requests 2000 --time-budget 2400 --workers 12 --financials --subunits --crawl-web --domain-candidates --wikidata --nav-jobs --nav-days 7 --bulk-roles
```

The batch filename is supplied at runtime; no precomputed profile or private key
is required. NAV's rotating public token is used for local experiments. Its
seven-day discovery window does not prove absence of older or unshared vacancies.
Role acquisition streams an official national archive with a process deadline.
The original gzip must remain beside the evidence DB for archive-row auditing.

Audit with the downloaded, checksum-pinned public starter:

```text
python scripts/check_starter_contract.py --input official-batch.jsonl --output out/profiles.jsonl --db out/evidence.sqlite3 --report out/validation.json
```

Curated receipts are under `evaluation/reports/v05-candidate-1500/`,
`v05-final-smoke-100/`, `v05-ui-full/` and `v05-clean-clone-final.json`.
Complete profiles, request traces, source bodies and the roles archive remain
local in ignored `out/` folders. Raw role/job evidence requires retention/privacy
review before hosting; the source package does not include it.

## Changes and limits

Financial and role extraction remains exact-company and source-backed. NAV jobs
require active/unexpired detail records and either an exact legal employer ID or
an official subunit-parent record. Candidate names and homepage links cannot
support facts on their own. Site publication still requires unique visible exact
company identity. New domain hypotheses are optional and separately proven.

Compared with the previous integrated 1,500 run, verified sites rose 8 → 15,
publications 2 → 6, and subunit claims 49 → 290. Financial profiles fell 1,179 →
1,174 while numeric claims rose 29,075 → 29,118. Live source times and scheduling
differ; this is observed extraction coverage, not verified recall or score.

The full unpaged report exposed browser timeouts. Inert templates and 20-result
pages corrected observed navigation/filtering problems while retaining every
profile and claim. The file remains roughly 50 MB; actual low-end phone load time
has not been measured. No full accessibility certification is claimed.

An Article/publisher-reference prototype found no additional nonduplicate records
on retained sources and was not promoted. Other unresolved gates remain: sparse
external coverage, independent disjoint semantic gold review, precise typed HTML
and feed evidence spans, validated PDF/OCR extraction, source-specific publication
rights, real operator contact, authorized remote publication and official scoring.
The 23-case local review packet is explicitly unreviewed, not a precision estimate.
