# FjordTrace v0.4 engineering validation

Validated on 13 October 2026 (Asia/Calcutta), Python 3.12.10, Windows.
Baseline: `5b8e9f29409560b141c2d13dd0a0795a6663d3b3`.

**Verdict: substantially improved and live-tested engineering prototype;
competition submission remains NO-GO.** Local starter-kit compatibility is
demonstrated. Official qualification, independent precision/recall, a public
remote commit and a legitimate submission are not demonstrated.

## Actual results

| Check | Result |
|---|---|
| Offline regression and adversarial suite | 40 passing tests |
| Synthetic regression | 100/100 outputs, 1,600 claims, zero integrity errors |
| Baseline live 100 | 100/100 outputs, 266 counted fetch starts, 93.938 seconds |
| Final live 100 | 100/100 outputs, 266 counted fetch starts, 92.328 seconds |
| Baseline numeric financial coverage | 0/100; all legacy-query requests returned 404 |
| Final numeric financial coverage | 100/100; 2,475 numeric claims |
| Disjoint live 1,100 | 1,100/1,100 outputs; 1,361 counted fetch starts; 445.375 seconds |
| Scale coverage | 396 financial profiles; 9 verified websites; 4 profiles with public activity; 0 jobs |
| Scale claims | 21,030 total; 9,758 numeric financial claims |
| Untouched downloaded starter validator | Pass on both real batches |
| Structural/hash/source-cell audit | Zero errors on both real batches |
| Immutable live snapshot replay | Second replay: zero material changes; zero network requests |
| Paid third-party APIs/models | No model or paid API used; declared API fees $0 |

All legal identities were retrieved live, including 1,100 identities through
11 successful real BRREG batch queries. The batches were sampled uniformly
without replacement from Builderr's 411,160-row published universe using seed
20261013. The two samples are disjoint. Both compressed and uncompressed
universe hashes matched the published values. See `evaluation/sampling.json`.

Report JSON files are in `evaluation/reports/`. Local complete profiles,
viewers, request traces and immutable SQLite sources are in `out/live-100/`
and `out/live-1100/`; these raw artifacts are excluded from Git. They contain
public company/role data and need retention/privacy review before public hosting.

The 100-company baseline/challenger comparison used the same 700-fetch-start
cap and 420-second budget. This proves a real structured financial extraction
improvement, not a pooled recall score. The scale run used configured limits of
2,000 fetch starts and 2,400 seconds. The private official runner's resource and
cutoff settings have not been supplied. Fetch starts are application accounting;
same-host transport redirects can add HTTP hops and must be reconciled with the
official request definition before certifying its outbound quota.

## Changes and evidence

- Correct live numeric API: `/regnskap/{orgnr}`. Consolidated `KONSERN` accounts
  are excluded from legal-company numeric results. Conflicting same-period
  company filings still cause abstention. Invalid/future reporting dates are rejected.
- Exact array/object JSON locators are resolved against stored bytes. The auditor
  checks amount, entity, scope, period and currency against the same source record.
  Full raw registry batch responses are stored alongside their entity projections.
- A process supervisor kills a hung worker and recovers durable finalized
  checkpoints. JSONL publication is atomic; persistence/projection failures emit
  failed envelopes without unsupported claims. Tests cover corrupt/full DB,
  rollback, projection failure, output replacement failure and process termination.
- Source outages expose historical supported claims separately from facts checked
  this run. A generic HTTP 410 no longer triggers automatic legal erasure.
- Website scripts cannot prove visible identity. Explicit conflicting identifiers
  override matching names. Expired jobs are excluded. Robots use the configured UA.
  A www redirect can only generate a separately verified candidate; cross-origin
  transport remains blocked. No website gain is claimed from this experiment.
- Optional official subsidiary edges preserve both legal identifiers and source
  locators; no brand/domain ownership is inferred from them.
- Frozen evaluator CSV(.gz) snapshots require a genuine acquisition timestamp,
  official source URL and matching archive hash in `<file>.metadata.json`.
- Arbitrary hard-coded confidence probabilities were removed.

## Reproduce from a clean source checkout

No runtime dependencies are required. Use Python 3.12+ from the repository root.

```text
python scripts/verify_release.py
python scripts/acquire_reference.py --universe
python -m fjordtrace --input evaluation/live-100.jsonl --output out/live-100/profiles.jsonl --db out/live-100/evidence.sqlite3 --report out/live-100/run.json --html out/live-100/profiles.html --max-requests 700 --time-budget 420 --financials --subunits --crawl-web --wikidata --expected-count 100
python scripts/check_starter_contract.py --input evaluation/live-100.jsonl --output out/live-100/profiles.jsonl --db out/live-100/evidence.sqlite3 --report out/live-100/validation.json
python -m fjordtrace --input evaluation/live-1100.jsonl --output out/live-1100/profiles.jsonl --db out/live-1100/evidence.sqlite3 --report out/live-1100/run.json --max-requests 2000 --time-budget 2400 --financials --subunits --crawl-web --wikidata --expected-count 1100
python scripts/check_starter_contract.py --input evaluation/live-1100.jsonl --output out/live-1100/profiles.jsonl --db out/live-1100/evidence.sqlite3 --report out/live-1100/validation.json
python scripts/replay_live_snapshots.py --input evaluation/live-100.jsonl --profiles out/live-100/profiles.jsonl --db out/live-100/evidence.sqlite3 --directory out/live-replay
```

The published starter archive is checksum-pinned; changes require review.
`check_starter_contract.py` calls its original `validate_envelopes` function and
records the validator's source hash. That validator checks count, uniqueness and
terminal states, not factual precision or the private scoring interface. FjordTrace
also preserves duplicate input rows; the starter validator rejects duplicate sets.

For a supplied frozen CSV, use `--bulk official.csv.gz`. Its metadata sidecar
must contain `source_url` equal to the official `/enheter/lastned/csv` URL,
the actual timezone-aware acquisition `retrieved_at`, and `sha256` for the exact
compressed file. Never label the present time as an older snapshot's acquisition.

## Remaining release gates

1. Independent human reviews of disjoint gold/adversarial samples. The seven
   financial cells in `evaluation/agent-reviewed-seed.jsonl` were visually
   corroborated against a real official PDF by the authoring agent; this is not
   independent human review or a population precision estimate.
2. Better measured exact-company website/jobs/news recall. Zero jobs and very
   sparse activity remain decisive weaknesses. No licensed search/jobs/news API
   account or permission has been configured. Source candidates cannot become facts.
3. Validated PDF/OCR table extraction. Five real account copies lacked extractable
   text with pypdf 6.10.0. No numeric OCR output was published. See
   `evaluation/pdf-experiment.json`; adding unvalidated OCR would weaken truth gates.
4. Precise HTML/RSS/JSON-LD spans and independent semantic review. JSON locators
   resolve exactly; generic typed selectors still do not establish exact spans.
5. Actual official cutoff, request definition, resource limits and frozen identity
   snapshot integration. The public local validator is insufficient certification.
6. Final source-specific permissions and privacy/retention review. BRREG identifies
   its entity/roles API as NLOD 2.0 in its [official documentation](https://data.brreg.no/enhetsregisteret/api/dokumentasjon/en/index.html).
   Website robots checks do not independently establish republication rights.
7. Reachable operator contact, accessible remote repository, frozen remote SHA,
   owner-authorized publication and submission. No contact identity was invented;
   no repository was pushed and no email was sent.

Costs exclude infrastructure, bandwidth, human review and potential future licences.
No qualification, winning probability or official score is estimated.
