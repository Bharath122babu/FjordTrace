"""Replay immutable live API snapshots twice without treating replay as live research."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fjordtrace.core import Budget, Fetcher, NetworkError, Response, run_batch, read_batch


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--profiles", type=Path, required=True)
    p.add_argument("--db", type=Path, required=True)
    p.add_argument("--directory", type=Path, required=True)
    args = p.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(l) for l in args.profiles.read_text(encoding="utf-8").splitlines()]
    frozen = {}
    with sqlite3.connect(f"file:{args.db.resolve()}?mode=ro", uri=True) as db:
        for row in rows:
            org = row["organization_number"]
            for ev in row["source_snapshots"]:
                if ev["extraction_method"] == "raw_official_batch_response":
                    continue
                url = ev["requested_url"]
                kind = ("entity" if "/enheter/" + org in url and not url.endswith("/roller") else
                        "roles" if url.endswith("/roller") else "subunits" if "/underenheter?" in url else
                        "finance" if "/regnskap/"+org in url else None)
                if not kind:
                    continue
                raw = db.execute("SELECT content FROM snapshots WHERE id=? AND organization_number=?",(ev["snapshot_id"],org)).fetchone()
                if not raw:
                    raise ValueError("Missing immutable replay source")
                frozen[(org,kind)] = Response(ev["url"],ev["http_status"],raw[0],ev["retrieved_at"])
    class Replay(Fetcher):
        def get(self, url, org, kind):
            if (org,kind) not in frozen:
                raise NetworkError("blocked", "Source was not present in the frozen replay")
            return frozen[(org,kind)]
    reports = []
    for iteration in (1,2):
        report = run_batch(read_batch(args.input), Replay(Budget(0,120),fixtures=args.directory),
                           args.directory/"replay.sqlite3",args.directory/f"replay-{iteration}.jsonl",
                           fetch_financials=True,fetch_subunits=True)
        report["mode"] = "immutable_live_snapshot_replay"
        reports.append(report)
    result = {"network_requests":0,"snapshot_origin":"previous live API run; not a new live run",
              "first_change_count": reports[0]["refresh_change_count"],
              "second_change_count": reports[1]["refresh_change_count"],
              "idempotent": reports[1]["refresh_change_count"]==0,
              "input_count":len(rows),"reports":reports}
    (args.directory/"report.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!='reports'},indent=2))
    return 0 if result["idempotent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
