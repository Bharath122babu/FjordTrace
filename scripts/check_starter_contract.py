"""Run the untouched downloaded Builderr validator and our stronger evidence audit."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--db", required=True, type=Path)
    p.add_argument("--report", required=True, type=Path)
    p.add_argument("--starter", type=Path, default=ROOT/"evaluation/reference/signalpost-starter-kit")
    args = p.parse_args()
    source = args.starter / "src/norway_company_agent/batch.py"
    if not source.is_file():
        p.error("Acquire the published starter kit with scripts/acquire_reference.py first")
    sys.path.insert(0, str(args.starter/"src"))
    from norway_company_agent.batch import validate_envelopes
    from fjordtrace.core import read_batch
    from fjordtrace.audit import run_audit
    rows = [json.loads(l) for l in args.output.read_text(encoding="utf-8").splitlines() if l.strip()]
    report = {"starter_validator_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "starter_validation": validate_envelopes(rows, len(read_batch(args.input))),
              "fjordtrace_audit": run_audit(args.input, args.output, args.db),
              "limitation": "Published local validator, not a private official run, factual precision review or score."}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["starter_validation"]["passed"] and report["fjordtrace_audit"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
