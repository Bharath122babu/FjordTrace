# Engineering and competitiveness audit — 2026-10-12

**Question:** can FjordTrace beat the public Signalpost entries? **Answer:** potentially, but not evidenced yet. The public page reports zero qualified entrants at its October 5 review, and already-strong entrants report that coverage, especially verified websites, is the bottleneck. A local engineering pass is not a Builderr score.

## Examined actual public repositories

- `navadeep-17/signal-post`: https://github.com/navadeep-17/signal-post — high-effort pipeline with registry, annual reports, roles, workplaces, source provenance and evaluator UI; public README describes internal 100-company qualification but distinguishes it from official Builderr scoring. The repo has test-driven precision gates and bounded request counts.
- `Nikil-logesh/signalpostagent`: https://github.com/Nikil-logesh/signalpostagent — local benchmarking, 100-company complete output, identity/financial/roles coverage; its dated README indicates zero verified websites in one benchmark.
- `thepros2014/signalpost-company-agent`: https://github.com/thepros2014/signalpost-company-agent — simple, no-paid-secret registry baseline, useful for one-row-per-org contract design but limited external recall.
- `sondreskarsten/brreg-json-fetcher`: https://github.com/sondreskarsten/brreg-json-fetcher — real registry financial ingestion/immutable ledger design; verifies the `regnskap/{orgnr}` route but the archived official financial spec also supports `?orgNummer=` (used in FjordTrace).

**The live repositories were read via their public web pages.** Direct git clone and full source checkout were not possible in this environment. Claims of their scores are clearly marked as author-reported unless independently shown on Builderr's public board.

## Score-critical problems and v0.2 changes

| Priority | v0.1 problem | v0.2 response | Evidence | Remaining risk |
|---|---|---|---|---|
| P0 | At 1,100 orgs, entity+roles could exceed 2,000-request cap and starve core identities | Reserve mandatory uncached entity lookups; optional lookups abstain at budget; batch BRREG by 100 | Mock 1,100 run: 1,100 identities, 1,100 outputs, 2,000 max requests | Official API multi-ID response/rate limit untested live |
| P0 | Output envelope names didn't match popular evaluator contracts | Added `organisation_number`, `run`, `changes`, `operations`, traceable `canonical_facts`, `canonical_profile`, `synthesis` | All synthetic outputs audited | Official parser schema still unverified |
| P0 | Financial field mapping not checked against source schema | Fixed documented `driftsresultat.driftsinntekter.sumDriftsinntekter` path; exact-org/dated/finite values; multi-year tracking | Regression including unrelated-company injection | Preview API unavailable, production unit validation needed |
| P0 | A Wikidata or fuzzy domain candidate could be confused with legal identity | Wikidata `P2333`+`P856` candidate-only; first-party page requires visible exact org ID | Candidate-only unit test | Identity confirmation may be too restrictive for recall |
| P1 | Only a registered address, not operating subunits | Official `overordnetEnhet` subunit search; exact-parent+subunit checksum | Wrong-parent injection test | Paged lists not exhausted, high per-org request cost |
| P1 | Evidence/summary lacked evaluator-facing canonical mapping | Claim pointer IDs and deterministic projections, zero LLM hallucination | Every synthetic claim's ID resolves | Comparison/synthesis may score poorly vs competitors |
| P1 | Host robots.txt 404 treated as unconditional block | Allow only robots HTTP 404, not 403/429/unknown | Code audit | Site terms must be reviewed; DNS rebinding protection remains open |
| P1 | Multiple filings in same year might conflict | Abstain on period-level conflict; source/raw history preserved | Financial source test | Need live revision ordering metadata |
| P2 | External footprint almost empty | Verified-site declared social links, generic company email, dated schema-only jobs/news | Static fixture tests | Rare homepage JSON-LD means recall still limited |
| P2 | No paid model needed | Deterministic extraction; no LLM calls | Runtime code inspection | Could benefit from a permitted model extraction fallback after proof gates |

## Option comparison

| Design | Accuracy potential | Coverage potential | Cost | Complexity | Decision |
|---|---|---|---|---|---|
| Registry-only | High | Low | Low | Low | Keep as fallback, cannot win on recall alone |
| Fully autonomous crawler/LLM | Weak identity guarantee | Potentially high | Higher | High | Reject until trusted evidence controls and real gold set |
| Official batch + reserved budget + exact-identity web candidates | High under publication gates | Medium, extensible | Low | Medium | **Selected** |

## What blocks a winning claim

1. **No permitted live 100-company smoke test was run in this environment.** Offline fictitious data cannot establish accuracy, financial coverage, search recall or website reachability.
2. **Full official runner/schema parity is not established.** Download Builderr's starter kit and compare output fields, flags and timing behavior; the public code of other entrants is informative but not official validation.
3. **Wikidata coverage is sparse and SPARQL queries are best-effort.** We need a permitted search/discovery provider with fresh-company trials and reverse attribution; unclear rights or wrong-company sites must be rejected.
4. **Site crawling needs production SSRF protections** (DNS resolution-to-connection pinning), source terms checks, rate limits and permitted access verification before enabling broadly.
5. **First-party careers/news extraction is conservative** and mostly captures JSON-LD from the homepage. Need evidence-driven expansion to same-owner subpages, dated RSS, and permitted jobs feeds. No fake vacancies.
6. **Financial PDF fallback and annual-report tables** are not implemented. Do not publish numbers extracted without company and period proof.
7. **No Builderr score:** target >=65/100 cannot be predicted credibly from mock tests.
8. **No public GitHub URL** and no contact details. Uploading the ZIP alone is not an entry.

## Promotion rule

A new connector is only enabled for an official run after a held-out dataset shows: zero material wrong-company published facts, all published facts cite resolvable source snapshot + date, higher checked coverage, bounded cost and runtime, and no regression in refresh diff semantics. Record known mistakes and explicit absences; never convert missing into zero.
