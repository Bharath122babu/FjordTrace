# Evaluation and limits

`python -m unittest discover -s tests -v` verifies input parsing, Mod-11 identity, exact-company denial, financial source schema and wrong-company quarantining, fiscal periods, page identity proof, refresh evidence preservation, 1,100-company mandatory-lookup request reservations, mock 11-request bulk registry prefetch, and the terminal-envelope contract.

Synthetic report: `out/synthetic-v02-report.json` and `out/synthetic-v02.jsonl` (100 input records; zero live network). Bulk tests and mock budget simulations are **not** real runtime/recall figures.

Missing tests that still matter: live API schema and pagination, real 100-company output, blind held-out recall, annual PDF OCR fidelity, restricted access / 429 backoff, concurrency and crash recovery under 45-minute budget, no DNS rebinding, renderer UX in mobile/desktop browsers, and official Builderr evaluator validation.

Success must be evaluated in this order: wrong-company publications (zero), claim evidence completeness (100%), verified factual precision, recall/coverage vs independently annotated cases, refresh false-change rate, and request/runtime/cost budget. Compare new strategies only against matched company cohorts.
