# Signalpost submission — do not send without completing every item

**v0.5 readiness:** Real 100/1,500 runs and public starter-validator checks now
exist. Full submission remains pending the gates in RELEASE_VALIDATION_V05.md.
Independent gold review, reliable external coverage, official runner semantics,
operator contact and authorized remote publication are still outstanding.

**Not yet an official submission.** This release intentionally does not invent a public GitHub URL, official score, live smoke-test evidence or contact identity.

**Agent name:** FjordTrace 0.5

**One command:**

```
python -m fjordtrace --input official-batch.jsonl --output out/profiles.jsonl --db out/evidence.sqlite3 --report out/report.json --html out/profiles.html --max-requests 2000 --time-budget 2400 --workers 12 --financials --subunits --crawl-web --domain-candidates --wikidata --nav-jobs --nav-days 7 --bulk-roles
```

**Tech:** Python >=3.12; stdlib only; no LLM; optional first-party HTTPS HTML, robots and RSS; registry and financial APIs from BRREG; optional Wikidata SPARQL discovery. NLOD 2.0 official registry; Wikidata CC0 candidates; individual sites subject to their specific rights/terms. Paid API fees $0 at present, infrastructure/network excluded. Actual run costs and requests must be measured.

**Before email to** `submit@builderr.ai`:
1. Download Builderr's current starter harness and confirm exact executable interface and JSON envelope schema.
2. Configure a compliant user-agent/contact and validate HTTPS/robots/source terms.
3. Run the required LIVE 100-company sample, independently sample-check claims and keep report/JSONL and source snapshot DB.
4. Local 1,500-company scale testing passed; confirm actual official deadlines, request definition and outbound/source policy before calling it official compatibility.
5. Push the tested, frozen version to a public GitHub repository; record the exact remote commit SHA.
6. Email repo URL, SHA, smoke-test report link, command, models/APIs/licences, measured costs and an actual human contact.

Revisions close October 18, 2026; Round 1 ends October 21. These dates are from the public participant brief and may be revised by the host. No submission action has occurred.
