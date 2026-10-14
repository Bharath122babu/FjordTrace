"""One-command evaluator CLI. Exit status zero for complete envelopes, not for accuracy."""
import argparse
import json
from pathlib import Path
import sys
from .core import Budget, Fetcher, read_batch, run_batch


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(prog="fjordtrace", description="Norwegian company research batch runner")
    parser.add_argument("--input", "--organisations", required=True, type=Path, help="Official Builderr organisation-number batch (JSONL/JSON/CSV/TXT)")
    parser.add_argument("--output", required=True, type=Path, help="One JSON result per input record, in input order")
    parser.add_argument("--db", type=Path, default=Path("out/evidence.sqlite3"), help="Persistent append-only evidence/history SQLite database")
    parser.add_argument("--html", type=Path, default=None, help="Optional standalone responsive HTML evidence browser")
    parser.add_argument("--report", type=Path, default=Path("out/run-report.json"), help="Machine-readable runtime report")
    parser.add_argument("--fixture-dir", type=Path, default=None, help="OFFLINE SYNTHETIC FIXTURES only; cannot qualify as a live smoke test")
    parser.add_argument("--max-requests", type=int, default=2000)
    parser.add_argument("--time-budget", type=float, default=2400, help="Seconds; defaults to 40 min to reserve shutdown slack")
    parser.add_argument("--timeout", type=float, default=5.0, help="Per-request timeout")
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--no-roles", action="store_true")
    parser.add_argument("--bulk-roles", action="store_true", help="Stream official public roles archive once; bounded memory, immutable archive and exact company rows")
    parser.add_argument("--subunits", action="store_true", help="Fetch exact-parent registered workplaces (one optional request/company)")
    parser.add_argument("--groups", action="store_true", help="Official exact-root parent/subsidiary edges; no inferred brand ownership")
    parser.add_argument("--no-batch-registry", action="store_true", help="Disable efficient official multi-company registry requests")
    parser.add_argument("--registry-snapshot", "--bulk", type=Path, help="Dated official BRREG JSONL(.gz), or CSV(.gz) with acquisition metadata sidecar")
    parser.add_argument("--wikidata", action="store_true", help="Wikidata exact-org website candidates (not claim evidence; requires --crawl-web)")
    parser.add_argument("--domain-candidates", action="store_true", help="Experimental single legal-name .no hypothesis when no declared site exists; requires separate exact website proof")
    parser.add_argument("--nav-jobs", action="store_true", help="Experimental official NAV feed: bounded recent discovery, exact employer identifier, active vacancies only")
    parser.add_argument("--nav-days",type=int,default=7,help="NAV discovery window in days (1..180, default 7); partial scans never prove absence")
    parser.add_argument("--financials", action="store_true", help="Official exact-company financial figures; validates entity, scope and reporting period")
    parser.add_argument("--crawl-web", action="store_true", help="Verified first-party research via homepage, contact, careers and news")
    parser.add_argument("--site-pages", type=int, default=4, help="Maximum topical pages per verified website (0..6)")
    parser.add_argument("--filing-years", action="store_true", help="Discover official annual-account PDF availability years; do not invent figures")
    parser.add_argument("--no-fair-share", action="store_true", help="Disable balanced optional request allocation")
    parser.add_argument("--run-id", help="Evaluator-supplied run identifier")
    parser.add_argument("--expected-count", type=int, help="Fail early on an unexpected batch size")
    parser.add_argument("--internal-worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--checkpoint", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.max_requests < 0 or args.time_budget <= 3 or args.workers < 1 or args.timeout <= 0 or not 0 <= args.site_pages <= 6 or not 1 <= args.nav_days <= 180:
        parser.error("Invalid resource budget")
    try:
        batch = read_batch(args.input)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        parser.error(f"Could not parse official batch: {e}")
    if not batch:
        parser.error("No input organisation numbers")
    if args.expected_count is not None and len(batch) != args.expected_count:
        parser.error(f"Expected {args.expected_count} inputs; received {len(batch)}")
    artifacts = [args.input, args.output, args.db, args.report] + ([args.html] if args.html else [])
    if len({p.resolve() for p in artifacts}) != len(artifacts):
        parser.error("Input, output, DB, report and HTML must use distinct paths")
    if args.fixture_dir is not None and not args.fixture_dir.is_dir():
        parser.error("Fixture directory missing")
    if not args.internal_worker:
        from .runtime import supervise
        try:
            return supervise(argv, args, batch)
        except (OSError, ValueError) as exc:
            print(f"Could not persist complete output: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
    budget = Budget(args.max_requests, args.time_budget)
    fetcher = Fetcher(budget, fixtures=args.fixture_dir, timeout=args.timeout)
    report = run_batch(batch, fetcher, args.db, args.output, workers=args.workers,
                       crawl_web=args.crawl_web, fetch_roles=not args.no_roles, fetch_financials=args.financials,
                       fetch_subunits=args.subunits, batch_registry=not args.no_batch_registry,
                       wikidata=args.wikidata and args.crawl_web, site_pages=args.site_pages,
                       filing_years=args.filing_years, fair_share=not args.no_fair_share,
                       registry_snapshot=args.registry_snapshot, checkpoint=args.checkpoint, run_id=args.run_id,
                       fetch_groups=args.groups, nav_jobs=args.nav_jobs, bulk_roles=args.bulk_roles,
                       domain_candidates=args.domain_candidates and args.crawl_web,nav_days=args.nav_days)
    from .runtime import atomic_text
    atomic_text(args.report, json.dumps(report, indent=2) + "\n")
    if report["output_count"] != report["input_count"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
