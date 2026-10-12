# Evaluation and measured status

## Verified locally, in the container

- Python 3.13.5, zero runtime dependencies (Python 3.12 is minimum declared but not separately tested here).
- `python -m unittest discover -s tests -v`: **10/10 passed**.
- `examples/synthetic-100.jsonl` to `out/synthetic-profiles.jsonl`: 100 inputs, 100 results, 100 synthetic fixture identities resolved.
- 1,500 claims from explicitly synthetic test fixtures (not real discoveries).
- Exact-company financial mismatch fixture: rejected; no financial amounts published.
- Website that lacks the organisation number: job withheld.
- Second run of the same data: no new change-log events.
- Changed company legal name: emits updated claim and retains immutable old source snapshot.
- Erasure path: removes stored claims/snapshots/history for the affected organisation number.
- Global budget counter cannot exceed its configured maximum.

## NOT verified

- Real 100-company live smoke test; official sources unreachable from the build container.
- Actual presence and current behavior of the legacy financial API endpoint.
- Exact output schema expected by the downloadable official Builderr starter kit.
- Coverage/precision/UX scores from the published Builderr evaluator.
- Official 1,000/1,100 company batch within real evaluator 45-minute / 2,000 request policy.
- Permission, robots and retention requirements for each discovered registry website.

## Source/field coverage

| Information family | Implementation | Limitation |
| --- | --- | --- |
| Legal entity | Exact organisation-number Brreg lookup | Requires live API |
| People | Brreg roles | No additional social discovery |
| Locations | Registered legal address | No subunit pagination yet |
| Filed accounts | Latest filing year, optional legacy financial figures | Legacy endpoint unreliable, no PDF parsing |
| Website | Declared Brreg hjemmeside | No search candidate discovery |
| Jobs | Exact-org verified site's homepage JSON-LD JobPosting | Does not follow careers pages |
| Public activity | Exact-org verified site's homepage JSON-LD NewsArticle/BlogPosting | Does not follow newsroom pages |
| Refresh | Versioned SQLite source/claim snapshots | Material dates depend on source |
| Browser UX | Static HTML with search and evidence links | Offline, no hosted deployment |

## Recommended next experiments

1. Download and inspect Builderr's own starter kit and test exact envelope/CLI compatibility; do not infer their schema from this brief alone.
2. Collect and manually inspect 100 *real* registered entities, including hard company groups, brands and special financial industries, using permitted APIs.
3. Measure recall on reviewed hard cases (not just synthetic fixture coverage).
4. Add official underentity records in a budget-aware way.
5. Build a validated discovery stage with strict reverse ownership checks to improve external-family recall.
6. Audit SSRF and DNS pinning, legal source terms, and clean-machine behavior before public deployment.

Current expected paid third-party API spend: **USD 0**; excludes compute and bandwidth.
