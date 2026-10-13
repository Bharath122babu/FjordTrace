# Threat model and source rules

**v0.4 update:** A generic HTTP 410 no longer authorizes history deletion.
Transaction rollback, source-tamper refusal, process supervision, atomic output,
exact JSON cell auditing and separate historical-claim states are implemented.
Raw live evidence remains local pending privacy/retention review. Transport
redirect hops need reconciliation with the official request-accounting contract.
The rules below describe the original baseline; this update supersedes its
legacy automatic-erasure behavior.

**Trust zones.** The official Norwegian organisation number and exact BRREG entity are high-trust identity sources. Company HTML, JSON-LD, XML feeds, Wikidata suggestions and arbitrary linked URLs are untrusted input. Never execute them or use them to bypass identity or source terms. Social accounts linked from a company page are represented only as *declared*, not separately verified.

**Outbound protection.** Public sites are requested over HTTPS and TLS SNI/certificate validation. DNS is resolved and screened for private, loopback, link-local, multicast, reserved and other non-global IPs; the chosen public IP is used directly in the TCP connection, stopping DNS-rebinding pivots. Every redirect is checked for same hostname and TLS. HTTP bodies, URLs and request time are bounded, and robots.txt must allow fetching. Note: `data.brreg.no` is the only special trusted government endpoint. The resolver itself must be trusted by the host. Credential-bearing requests are never sent to external websites.

**Evidence publication gate.** Material claims need a source snapshot with timestamp, cryptographic hash and extraction selector, and they must match the requested entity. Third-party search results and Wikidata are candidate discovery only. Finance requires exact BRREG `virksomhet.organisasjonsnummer`, dated period end, numeric finite amount and source provenance. A document without a reliable parsing path is not evidence of a specific financial value.

**Refresh invariants.** New snapshots are retained, old claims remain queryable, and a source failure cannot imply disappearance of an old role or location. A partially observed subunit list cannot retire prior subunits; unknown financial extraction cannot retire prior numeric accounts. Changing year endpoints does not fabricate numeric amounts. Legal erasure uses an explicit registered signal and removes stored detail according to the legacy policy; production deployments must review deletion obligations and legal basis.

**Still needs production verification.** Individual sites' access terms/licences, NLOD redistribution conditions for the exact data used, robots policy for real targets, platform rate policies, privacy treatment of roles, safe permissions on SQLite files, and external evaluator execution environment. We intentionally do not scrape LinkedIn, Meta, Glassdoor, Google or Indeed through unofficial clients. Test proxy and pinned-host networking compatibility in the actual evaluator environment before enabling the crawler.
