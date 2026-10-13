# Testing methodology and score honesty

**Current v0.4 evidence:** 40 tests pass, both real 100- and 1,100-company
batches completed and passed the downloaded starter validator plus exact source
cell/hash auditing. A frozen live-snapshot replay is idempotent. Read
RELEASE_VALIDATION.md and evaluation/reports/ for measured details. The historical
v0.3 build-container results below are preserved as the baseline.

## Tests actually executed in this container

- `python -m compileall -q fjordtrace tests`
- `python -m unittest discover -s tests -q` — 29 passing tests
- 100-company synthetic fixture CLI in a newly created Python virtual environment (no Python packages installed) — 100 outputs, no missing rows
- `python -m fjordtrace.audit ...` — zero structural/evidence integrity errors on synthetic outputs
- Mocked-network 1,100-company stress test — all 1,100 envelopes emitted; global requests bounded to 2,000

These confirm code behavior, **not** the official competition's 50 recall / 30 evidence / 12 synthesis / 8 UX scoring.

## Hand-reviewed benchmark

Use `python -m fjordtrace.benchmark` with gold JSONL containing *independently verified facts* and any explicitly reviewed wrong facts, using `evaluation/gold-template.jsonl` as a schema guide. For each field family, scored coverage proxy = 0.7 × (companies recovered / companies with gold claims) + 0.3 × (individual gold claims recovered / all gold claims). Unknown claims remain `unjudged` unless independently checked. Challenger promotion is rejected if it publishes any material known false claim or fails a minimum recall gain. There are separate source/evidence and runtime gates.

## Remaining mandatory test

Download Builderr's true starter reference agent and evaluator, run **real** 100-company smoke, and compare on a held-out and disjoint manual gold sample. Do not submit these synthetic result files as the mandatory live smoke report.
