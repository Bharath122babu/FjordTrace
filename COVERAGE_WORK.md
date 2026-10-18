# Work toward the 65-point qualification threshold

The official score remains unknown. Prior conversational numerical score and
selection estimates were subjective guesses, not measurements or validated bounds.
The objective is an official score above 65, not a local proxy labelled as that score.

The v0.4 scale test completed, but fixed source quotas left 639 of its configured
2,000 fetch starts unused. Only 398 financial requests were attempted, producing
396 financial profiles. Broad numeric coverage is a concrete improvement target.

The current challenger reserves up to 60% of remaining requests for financials,
bounds site requests by candidate demand and up to 25% of the budget, and divides
the remainder across other enabled sources. This trades leadership/subunit breadth
for financial breadth under a tight budget; the comparison must report both gains
and losses. It is not an asserted optimal evaluator weighting.

Website changes retain exact visible organisation-number proof, increase the HTML
cap to 2 MB to reach footers after large script blocks, inspect up to four linked
identity pages, and follow linked news/career items within the topical page cap.
A publisher URL on a proven company origin supports a labelled company-site
publication; it never overrides a conflicting explicit organisation identifier.

Every additional same-host redirect now reserves another request before issuing
it, for official and pinned website transport. Accounting is a conservative bound:
reservations that fail DNS or URL checks may not issue an HTTP request.
Wikidata's HTTP 429 stops the batch discovery loop instead of repeated querying.

## Official NAV experiment

[NAV documentation](https://navikt.github.io/pam-stilling-feed/) describes its free
vacancy feed and a rotating public token for experiments. A registered consumer
token may be supplied through `NAV_FEED_TOKEN` for an authorized deployment;
tokens and authorization headers are never stored in claim artifacts or logs.

`--nav-jobs` performs a bounded recent feed discovery scan, uses legal names
only to select details to fetch, and publishes only active, unexpired vacancies
whose detailed employer organisation number matches the input exactly, or whose
exact registered workplace is linked to the legal input by a fetched BRREG subunit
record. Both identifiers and both evidence sources are retained. Vacancies
do not need website proof when official employer identity supports them. Dates,
title, status and employer are audited against the immutable detailed source.
The public token does not establish final competition authorization.

The initial window was 30 days. Two isolated 1,100-company experiments on 15
October then compared a 30-day window with a recent seven-day window. Both read
fresh official registry records and both passed the public starter validator and
source-integrity audit. They do not compare full-profile coverage or accuracy.

| NAV experiment | 30 days | 7 days |
|---|---:|---:|
| Observed feed update entries | 30,000 | 12,635 |
| Observed distinct ad identifiers | 12,927 | 6,222 |
| Index pages (2,000-entry request) | 15 | 8 |
| NAV preparation requests | 20 | 11 |
| Reached feed end for requested window | No | Yes |
| Publishable jobs in random sample | 0 | 1 |
| Whole isolated batch runtime, seconds | 140.516 | 97.938 |

The seven-day result contains one exact, officially linked subunit employer, not
a name-based company match. Thirty-day candidates included two now-inactive ads.
The default is now seven days; `--nav-days 30` reproduces the wider discovery
window. Even reaching the recent feed end does not prove that older active jobs
or ads outside NAV's shared feed are absent.

NAV's [controller implementation](https://github.com/navikt/pam-stilling-feed/blob/e9d3f323323a6b7fbe87d58f53bb8ec6ff6a88a6/src/main/kotlin/no/nav/pam/stilling/feed/FeedController.kt)
supports larger pages. We request only 2,000 entries under the existing response
size cap. The URL allowlist accepts only that bounded page-size option, and never
queries on detailed ad URLs. New counters distinguish updates from distinct ads.
Legal-name/branch variants still only select details to fetch; exact detailed
employer and official parent proof remain mandatory. Repeated ads at the same
workplace reuse the fetched official parent record within the batch.

An employer homepage from a publishable NAV job is now an unverified candidate;
it never becomes a registry-declared website claim. Multiple differing employer
homepages cause abstention from that discovery route. Normal robots and exact
visible legal-company number proof still precede any site facts. All 72 tests
passed after these changes. Full integrated coverage remains to be measured.

Discovery is incomplete: older active ads, unmatched brands, unresolved subunit
employers and ads outside the shared NAV feed are missed. Missing results are marked blocked
or partial, not evidence that no jobs exist. The scan uses at most 60 top-level
requests and up to 15% of remaining time (capped at 120 seconds). Feed index calls
have a 30-second ceiling within the global deadline, because five seconds failed
in the first live experiment. Any successful claims from partial scans remain
individually revalidated against the detailed source.

[NAV terms](https://arbeidsplassen.nav.no/vilkar-api) require updating changed ads
and removing inactive ones from published result lists. Only current active ads
are emitted in the current job list; historical records must not be presented as
active vacancies. The local SQLite source bodies may contain contact details.
They require a defined retention policy and privacy review before public hosting.
NAV's application links must be used if a future UI offers an apply action.
No public job-board deployment is made by this experiment.

The first challenger live 100 completed with zero fallback rows and passed the
public starter validator and evidence audit. Its NAV index timed out and yielded
no jobs. This failed experiment is retained under `out/v05-live-100/`.
The first revised scale experiment failed the evidence audit because two companies
shared a website snapshot identifier. Snapshot identifiers are now scoped to the
company as well as URL/body; the corrected `v05-final-1100` passed. It found 1,097
financial profiles but only 294 leadership profiles, a real quota tradeoff.

The subsequent `v05-bulk-1100` experiment downloaded the official BRREG roles
archive once and retained its original gzip bytes. All 1,100 requested rows were
matched and audited against their exact archive row index and hash. Acquisition
uses a process deadline and falls back to individual roles when unavailable.
The archive contains personal information and is retained locally only.

| Measure on identical 1,100-company inputs | v0.4 | Bulk challenger |
|---|---:|---:|
| Completed profiles | 1,100 | 1,100 |
| Financial profiles | 396 | 814 |
| Leadership profiles | 531 | 1,100 |
| Verified websites | 9 | 10 |
| Job records | 0 | 0 |
| Company-site publications | 13 | 6 |

The bulk experiment used 1,966 request reservations and 1,053.797 seconds. Registry
batch discovery failed after 500 prefetched entities, requiring individual entity
requests and reducing the remaining financial quota. This is a measured coverage
gain with losses, not a proven recall improvement: sources were live at different
times and no independently reviewed reference pool was supplied. All 33,428 claims
passed structural/evidence auditing; the public starter validator also passed.
A deliberately selected legal-parent NAV case separately produced two active jobs
with exact official subunit affiliation. That case does not establish random recall.

## Learning from public entrants

See [COMPETITOR_LESSONS.md](COMPETITOR_LESSONS.md) for pinned repositories and
source references. The published leader already has full synthesis/UX points,
while recall is 13.82/50. This supports prioritising verified external discovery
alongside readable output. Repository self-estimates are not official scores.

An original deterministic brief now uses only available canonical facts, preserves
financial periods/currencies/units and attaches section-specific evidence IDs.
It adds no source claims or network calls. All 61 tests and the 100-company synthetic
verification passed after this addition. The completed bulk live worker had loaded
the earlier summary projection; its live result does not validate the new brief.

## Optional domain discovery experiment

`--domain-candidates --crawl-web` tests one bounded `.no` domain derived from the
exact legal registry name when no registry/Wikidata site is available. Names are
not evidence: no registry-declared URL claim is emitted for a hypothesis. Normal
robots, public DNS/TLS, request quotas, source snapshots and the unique visible
exact-company number gate all still apply. No search service or private key is used.

On the existing random 100-company inputs, `v05-domain-100` completed 100/100 in
84.078 seconds with 320 request reservations. All 100 financial and leadership
profiles were retained. Three hypotheses independently passed website identity
checks versus zero verified sites in the v0.4 run. No jobs or dated publications
were found. Starter validation and all 3,716 claims' integrity checks passed.
The older run used 266 requests; time/source changes prevent claiming a controlled
accuracy or performance gain. This is a small observed discovery gain, not recall.

The experiment revealed a robots-stage www-alias gap. Aliases discovered there
now receive a separate robots request and exact identity check, as homepage
aliases already did. The crawler never follows a cross-origin redirect implicitly.
The following `v05-domain-final-100` rerun completed but failed the audit: two
requested paths resolved to the same final URL/body, creating a duplicate snapshot
entry in one profile. That failed report is retained. The collector now reuses
identical immutable snapshots and citation metadata within a company. All 67 tests
passed, including the new canonical-page collision regression. The corrected
`v05-domain-verified-100` completed 100/100 in 84.140 seconds with 347 request
reservations, three verified sites and all 100 financial/leadership profiles.
The public starter validator and 3,716-claim source-integrity audit both passed
with zero errors. No jobs or publications were found. This run includes the new
brief projection and both crawler repairs. The earlier experiments remain distinct
from this corrected run.

## Integrated 1,500-company workload and comparison interface

Engine checkpoint `f4f0abfa46ec0ab90b7733ece237d4e11064db76` completed the shuffled
1,500-company local batch (including 300 newly sampled companies) in 866.219
seconds with 1,764 request reservations under the configured 2,000/2,400-second
limits. It returned every company with no fallback rows. The public starter
validator and 47,427-claim integrity audit passed with zero audit errors; 1,499
archive rows were verified against the original gzip file.

Observed profiles: 1,179 with financial figures, 1,499 with registered role data,
eight with verified websites, two with jobs and one with two company-site
publications. Registered role data includes professional roles such as auditor
and bookkeeper; its count is not a claim that every company has a verified CEO.

The predeclared 1,100-company subset was extracted from this full workload only
for like-company comparison with v0.4. Financial profiles increased 396 → 864,
registered-role profiles 531 → 1,100 and jobs 0 → 1. Verified websites fell 9 → 6
and publications 13 → 2. This is not a uniform improvement or a certified recall
gain. The full 1,500-company run and the derived subset have separate artifacts.

One archive cache miss exposed a quota defect: reserving a weighted share for one
remaining role lookup left 236 usable requests unallocated. The allocator now
redistributes capped-family leftovers across remaining enabled demand, preserving
the overall limit and financial/site ceilings. Declared and independently
discovered URL candidates are now scheduled before speculative domain hypotheses;
the original input/output order remains fixed. Their live benefit is still pending.

The local viewer now supports two-company comparisons, selection across searches,
removing one selection and clearing both. Every supported amount retains its
currency, unit and period, with source links; unsupported amounts remain unknown.
Public job links and official employer-parent identity sources remain distinct.
The display calls all role records "registered roles" rather than treating
professional providers as company leadership.

Browser QA used 100 earlier smoke profiles plus the NAV-positive profile from
the isolated 1,100 test. Its 101-result preview is not the integrated batch.
Desktop and a 390×844 mobile override were checked; an initial mobile clipping
issue was corrected. The final mobile document width equalled its viewport
width (375 px), and comparison width equalled content width (321 px). Search,
selection limits, replacement, clearing and employer-source links worked; no
browser console errors were observed. See `evaluation/reports/v05-ui/` for
receipts and actual screenshots. This does not establish full accessibility
compliance or an official UX score.

The v0.5 candidate includes these post-workload repairs and display changes;
all 78 tests and the synthetic 100-company verification passed. The preceding
integrated run cannot be used as live validation of these later changes.

## Measured v0.5 candidate results

The repaired engine at `b0895abef8ff1cf81c8c5c7c47794c940d521542` completed all
1,500 companies in 975.109 seconds with exactly 2,000 request reservations and
zero fallback rows. Starter validation and the 47,730-claim source-integrity audit
passed. Paid source/model API fees remained zero. This is within the locally
configured limits, not certification against unspecified official limits.

| Same 1,500-company workload | Earlier integrated run | Repaired candidate |
|---|---:|---:|
| Financial profiles | 1,179 | 1,174 |
| Registered-role profiles | 1,499 | 1,499 |
| Verified websites | 8 | 15 |
| Job records | 2 | 2 |
| Company-site publications | 2 | 6 |
| Registered-subunit claims | 49 | 290 |
| Financial claims | 29,075 | 29,118 |

The repaired allocation used the 236 previously stranded request reservations
for subunit lookups. Website priority increased observed site/publication breadth;
financial profile breadth fell slightly while numeric claim count rose. Live
source times and scheduling differ. No private reference pool or independent
semantic gold review was used, so no official score, precision or recall follows.

A separate prototype for generic Article/publisher-reference extraction found
zero additional nonduplicate publications on both retained verified-page sets.
It was not integrated into production. Its frozen source, tests and checksums are
retained locally under `out/v05-publication-experiment/`; probe receipts are kept
with the experiment reports. This avoids shipping unsupported extra complexity.

The generated full viewer was about 49.8 MB. Browser navigation/filtering exposed
timeouts when all 1,500 profiles were live DOM nodes. The viewer now keeps inert
profile templates and renders 20 matching profiles at a time, without truncating
the dataset or source claims. Browser checks on the full retained dataset verified
75 pages, page navigation, exact-number search, selection across filtering and
source-linked comparison. Mobile document width matched viewport width; no console
errors were observed. The file remains large and real low-end phone performance
has not been measured. See `evaluation/reports/v05-ui-full/`.

All 79 regression/adversarial tests and the synthetic 100-company verification
passed after pagination. Research-engine source files are unchanged from the
live candidate; viewer pagination was separately projected and browser-tested
on that candidate's retained profiles.

## Unresolved qualification gates

Source checkpoint `31523799098f232ae9052d19390367d440b1c536` was cloned into a new
folder, installed with `python -m pip install .` in an empty Python 3.12.10 virtual
environment, and passed all 67 tests plus the 100-company synthetic verification.
The installed wheel was also imported from its `site-packages` outside the clone.
See [the clean-clone receipt](evaluation/reports/v05-clean-clone.json).
The local engineering checkpoint archive is named
`release/FjordTrace-3152379-Engineering-Checkpoint.zip`; this is a development
checkpoint with package version 0.4.0, not a promoted competition release.

- Independent review of disjoint financial, employer, website, role and news facts.
- Measured external discovery recall against an independent opportunity set.
- Frozen official cutoff, source policies and actual evaluator resource settings.
- Registered feed authorization, required operator contact and source retention.
- Accessible remote repository and owner-authorized official evaluation/submission.

The local validator establishes envelope completion, not a 65-point score.

## 18 October: legal identity provenance correction

Fixed the activity claim selector when the registry supplies only
`vedtektsfestetFormaal`: the claim now cites that field instead of the absent or
empty `aktivitet` field. A focused source-response regression exercises the full
batch/persistence/audit path and confirms the purpose remains published with
resolvable provenance. Previously this case could fail finalization and lose the
company's otherwise supported facts.

The source audit now checks legal identity claim values and displayed legal
identity values against the immutable registry source, requires the correct
company number and source type, and rejects selectors for a different field.
Adversarial checks alter the claim name, displayed name, or field key while
leaving the retained evidence intact. All are rejected. Full offline verification
passes 81 tests and 100 synthetic profiles / 1,600 claims with zero audit errors.
This strengthens a specific automated check; it does not provide independent
human review or measure precision, recall or an official score. The user reports
having no reviewer, so the 23-case review packet remains unreviewed.

The strengthened audit was also applied to the unchanged retained live outputs:
100 profiles / 3,810 claims and 1,500 profiles / 47,730 claims both pass with zero
audit errors. The larger audit also revalidated 1,499 original roles-archive rows.
Receipts: `evaluation/reports/v05-identity-provenance/`. No new crawl or increase
in measured live coverage is claimed for this correction.
