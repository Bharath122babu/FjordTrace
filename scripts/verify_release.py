#!/usr/bin/env python3
"""Single-command repeatable release verification; does not access external network."""
from __future__ import annotations
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def call(args, *, quiet=False):
    proc=subprocess.run([sys.executable,*args],cwd=ROOT,text=True,capture_output=True)
    if proc.returncode:
        print(proc.stdout)
        print(proc.stderr,file=sys.stderr)
        raise SystemExit(proc.returncode)
    if not quiet:
        print(proc.stdout[-3500:])
    return proc

def main():
    call(['-m','compileall','-q','fjordtrace','tests'],quiet=True)
    tests = call(['-m','unittest','discover','-s','tests','-q'])
    test_count = int(re.search(r'Ran (\d+) tests', tests.stderr).group(1))
    with tempfile.TemporaryDirectory(prefix='fjordtrace-verify-') as temp:
        folder=Path(temp)
        output=folder/'100.jsonl'; db=folder/'raw.sqlite3'; stats=folder/'run.json'; audited=folder/'audit.json'
        call(['-m','fjordtrace','--input','examples/synthetic-100.jsonl','--output',str(output),'--db',str(db),
              '--report',str(stats),'--fixture-dir','fixtures','--financials','--crawl-web'],quiet=True)
        call(['-m','fjordtrace.audit','--input','examples/synthetic-100.jsonl','--output',str(output),
              '--db',str(db),'--report',str(audited)],quiet=True)
        r=json.loads(stats.read_text())
        a=json.loads(audited.read_text())
        assert r['input_count']==r['output_count']==100 and a['valid'], (r,a)
        print(json.dumps({'release_verification':'passed','unit_tests':test_count,'synthetic_profiles':r['output_count'],
                          'published_synthetic_claims':r['published_claims'],
                          'evidence_integrity_errors':a['audit_error_count'],
                          'live_evaluator_score':'NOT MEASURED'},indent=2))

if __name__=='__main__':main()
