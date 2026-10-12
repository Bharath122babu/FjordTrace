# Submission checklist (NOT READY)

1. In a network-connected, clean Python 3.12+ environment, download the official Builderr starter kit and evaluator contract: https://builderr.ai/signalpost-starter-kit.tar.gz and https://www.builderr.ai/docs/signalpost-evaluation-harness.md. Compare exact input and envelope schema. Adapt FjordTrace as needed.
2. Create a **real** 100-company development smoke test using the published eligible universe, not synthetic fixtures. Publish the actual JSONL run report, request count, source licencing decisions, and critical error cases. Avoid using the hidden official batch as the development corpus.
3. Run a full 1,000/1,100 public-scale rehearsal under the evaluator's actual current runtime and request ceilings. Track p50/p95, cost, claim recall vs hand-reviewed gold set, and wrong-company rate. Stress temporary API failure and refreshing changed values.
4. Verify source rights, redirect/DNS safety, account retention, privacy and platform access. Obtain permission for any external platform methods requiring permission.
5. Publish to a **public repository** you control, commit exact source/tests/report, pin the exact SHA, and verify clean-machine operation at that SHA.
6. Email `submit@builderr.ai` with agent name FjordTrace, repository URL, exact published commit SHA, one run command, links to **real** smoke-test report and source-rights/cost declarations, and your contact information.

No submission was sent from this environment and no official qualification is claimed. Revision cutoff 18 October 2026; event closes 21 October 2026 per the participant brief. Recheck the page before sending.
