"""Atomic artifacts and a process boundary for the evaluator's wall-clock limit."""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def failure_record(org: str, source: str, message: str, run_id: str, started_at: str) -> dict:
    from .core import company_envelope, FAMILIES, utcnow
    from .contract import terminal_metadata
    record = company_envelope(org)
    record["status"] = "failed"
    record["availability"] = dict.fromkeys(FAMILIES, "failed")
    record["refresh"]["persistence_state"] = "not_committed"
    record["errors"] = [{"source": source, "state": "failed", "message": message}]
    terminal_metadata(record, run_id, started_at, utcnow())
    return record


def supervise(argv: list[str], args, inputs: list[str]) -> int:
    """Kill the worker at the limit; recover only durable, finalized checkpoints.

    This does not promise output on an unwritable filesystem. Such failures have
    a nonzero exit and preserve a previously published atomic artifact.
    """
    from .core import utcnow, normalized, STATES
    started_at = utcnow()
    started = time.monotonic()
    run_id = args.run_id or "fjordtrace-" + started_at.replace(":", "")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fjordtrace-supervisor-", dir=args.output.parent) as temp:
        checkpoint = Path(temp) / "checkpoints.jsonl"
        child_report = Path(temp) / "report.json"
        child_argv = list(argv) + ["--internal-worker", "--checkpoint", str(checkpoint),
                                  "--report", str(child_report), "--run-id", run_id]
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with tempfile.TemporaryFile(mode="w+b") as log:
            proc = subprocess.Popen([sys.executable, "-m", "fjordtrace", *child_argv],
                                    stdout=log, stderr=log, creationflags=creationflags)
            stopped = False
            try:
                proc.wait(timeout=max(0.1, args.time_budget - (time.monotonic() - started)))
            except subprocess.TimeoutExpired:
                stopped = True
                proc.kill()
                proc.wait(timeout=5)
            log.seek(0)
            child_log = log.read().decode("utf-8", "replace")[-4000:]
        records = {}
        if checkpoint.exists():
            for line in checkpoint.read_text(encoding="utf-8").splitlines():
                try:
                    record = json.loads(line)
                    org = record["organization_number"]
                    if org in inputs and record.get("run", {}).get("run_id") == run_id:
                        records[org] = record
                except (ValueError, KeyError, TypeError):
                    # A killed write can leave one truncated final line.
                    continue
        if child_report.exists():
            report = json.loads(child_report.read_text(encoding="utf-8"))
        else:
            report = {"mode": "offline-fixture" if args.fixture_dir else "live",
                      "outbound_requests": None, "external_api_cost_usd": 0.0,
                      "note": "Worker interrupted; request accounting unavailable. No score inferred."}
        fallback = sum(org not in records for org in inputs)
        for org in dict.fromkeys(inputs):
            if org not in records:
                records[org] = failure_record(org, "runtime", "Worker deadline or failure before durable completion", run_id, started_at)
        ordered = [records[org] for org in inputs]
        atomic_text(args.output, "".join(normalized(record) + "\n" for record in ordered))
        report.update(input_count=len(inputs), output_count=len(ordered),
                      supervisor_terminated_worker=stopped, worker_exit_code=proc.returncode,
                      recovered_fallback_rows=fallback, elapsed_seconds=round(time.monotonic()-started, 3),
                      status_counts={s: sum(r["status"] == s for r in ordered) for s in STATES},
                      published_claims=sum(len(r["claims"]) for r in ordered),
                      profiles_with_verified_identity=sum(r["availability"]["legal_identity"] == "available" for r in ordered))
        if proc.returncode and not stopped:
            report["worker_diagnostics"] = child_log
        report.setdefault("artifact_errors", [])
        if args.html:
            try:
                from .viewer import generate
                generate(args.output, args.html)
            except Exception as exc:
                report["artifact_errors"].append({"artifact": "html", "error": type(exc).__name__})
        try:
            atomic_text(args.report, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        except OSError as exc:
            report["artifact_errors"].append({"artifact": "report", "error": type(exc).__name__})
        print(json.dumps({k: v for k, v in report.items() if k != "request_trace"}, indent=2, ensure_ascii=False))
        return 0
