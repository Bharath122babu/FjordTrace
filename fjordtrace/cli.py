"""One-command evaluator CLI. Exit status zero for complete envelopes, not for accuracy."""
import argparse
import json
from pathlib import Path
import sys
from .core import Budget, Fetcher, read_batch, run_batch


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fjordtrace", description="Norwegian company research batch runner")
    parser.add_argument("--input", required=True, type=Path, help="Official Builderr organisation-number batch (JSONL/JSON/CSV/TXT)")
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
    parser.add_argument("--subunits", action="store_true", help="Fetch exact-parent registered workplaces (one optional request/company)")
    parser.add_argument("--no-batch-registry", action="store_true", help="Disable efficient official multi-company registry requests")
    parser.add_argument("--registry-snapshot", type=Path, help="Optional evidence-dated official BRREG bulk JSONL(.gz); requires _cache_retrieved_at and _cache_source_url")
    parser.add_argument("--wikidata", action="store_true", help="Wikidata exact-org website candidates (not claim evidence; requires --crawl-web)")
    parser.add_argument("--financials", action="store_true", help="Try legacy financial key-figures endpoint; validates identity and year")
    parser.add_argument("--crawl-web", action="store_true", help="Verified first-party research via homepage, contact, careers and news")
    parser.add_argument("--site-pages", type=int, default=4, help="Maximum topical pages per verified website (0..6)")
    parser.add_argument("--filing-years", action="store_true", help="Discover official annual-account PDF availability years; do not invent figures")
    parser.add_argument("--no-fair-share", action="store_true", help="Disable balanced optional request allocation")
    args = parser.parse_args(argv)
    if args.max_requests < 0 or args.time_budget <= 3 or args.workers < 1 or not 0 <= args.site_pages <= 6:
        parser.error("Invalid resource budget")
    try:
        batch = read_batch(args.input)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        parser.error(f"Could not parse official batch: {e}")
    if not batch:
        parser.error("No input organisation numbers")
    if args.fixture_dir is not None and not args.fixture_dir.is_dir():
        parser.error("Fixture directory missing")
    budget = Budget(args.max_requests, args.time_budget)
    fetcher = Fetcher(budget, fixtures=args.fixture_dir, timeout=args.timeout)
    report = run_batch(batch, fetcher, args.db, args.output, workers=args.workers,
                       crawl_web=args.crawl_web, fetch_roles=not args.no_roles, fetch_financials=args.financials,
                       fetch_subunits=args.subunits, batch_registry=not args.no_batch_registry,
                       wikidata=args.wikidata and args.crawl_web, site_pages=args.site_pages,
                       filing_years=args.filing_years, fair_share=not args.no_fair_share,
                       registry_snapshot=args.registry_snapshot)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.html is not None:
        from .viewer import generate
        generate(args.output, args.html)
    print(json.dumps(report, indent=2))
    if report["output_count"] != report["input_count"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
