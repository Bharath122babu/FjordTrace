"""Boundary tests: process termination, durable publication, company scope."""
import json
import contextlib
import io
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fjordtrace.core import Agent, Budget, Fetcher, Response, Store, read_batch, run_batch
from fjordtrace.provenance import resolve_json_path
from fjordtrace.runtime import atomic_text, supervise
from fjordtrace.siteintel import exact_organization, parse_page

ROOT = Path(__file__).resolve().parents[1]
ORG = read_batch(ROOT / "examples/synthetic-100.jsonl")[0]


class BoundaryTests(unittest.TestCase):
    def test_finalization_fault_preserves_input_order_and_old_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = ([ORG, "bad", ORG], Fetcher(Budget(2000, 30), fixtures=ROOT / "fixtures"), root / "db", root / "out")
            with patch("fjordtrace.contract.finalize", side_effect=ValueError("bad projection")):
                result = run_batch(*args)
            rows = [json.loads(l) for l in (root / "out").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["organization_number"] for r in rows], [ORG, "bad", ORG])
            self.assertTrue(all(r["status"] == "failed" and not r["claims"] for r in rows))
            self.assertEqual(result["output_count"], 3)
            with sqlite3.connect(root / "db") as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM claims").fetchone()[0], 0)
            db.close()

    def test_db_fault_emits_no_undurable_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(Store, "commit", side_effect=sqlite3.OperationalError("disk full")):
                run_batch([ORG], Fetcher(Budget(2000, 30), fixtures=ROOT / "fixtures"), root / "db", root / "out")
            record = json.loads((root / "out").read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "failed")
            self.assertEqual(record["source_snapshots"], [])
            self.assertEqual(record["refresh"]["persistence_state"], "not_committed")

    def test_corrupt_db_still_emits_every_row_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "db").write_bytes(b"corrupt sqlite")
            fetcher = Fetcher(Budget(2000, 30))
            result = run_batch([ORG, "bad"], fetcher, root / "db", root / "out")
            self.assertEqual(result["output_count"], 2)
            self.assertEqual(fetcher.budget.count, 0)

    def test_store_transaction_rolls_back_partial_snapshot_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db")
            record, raw = Agent(Fetcher(Budget(20, 30), fixtures=ROOT / "fixtures")).research(ORG)
            # Fail after snapshot inserts, inside the same transaction.
            record["claims"][0].pop("field")
            with self.assertRaises(KeyError):
                store.commit(record, raw)
            self.assertEqual(store.db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 0)
            store.close()

    def test_atomic_write_does_not_replace_existing_result_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out"
            path.write_text("old result", encoding="utf-8")
            with patch("fjordtrace.runtime.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    atomic_text(path, "new result")
            self.assertEqual(path.read_text(), "old result")

    def test_hidden_scripts_never_prove_website_identity(self):
        _, visible = parse_page(f'<script>var company="{ORG}";</script><style>{ORG}</style><p>Welcome</p>')
        self.assertNotIn(ORG, visible)
        self.assertFalse(exact_organization({"name": "Exact AS", "identifier": "999999999"}, ORG, "Exact AS"))

    def test_finance_uses_legal_company_accounts_and_exact_array_locator(self):
        class Finance(Fetcher):
            def get(self, url, org, kind):
                if kind == "finance":
                    rows = [{"regnskapstype": scope, "virksomhet": {"organisasjonsnummer": org},
                             "regnskapsperiode": {"tilDato": "2025-12-31"}, "valuta": "NOK",
                             "eiendeler": {"sumEiendeler": value}}
                            for scope, value in [("KONSERN", 999999), ("SELSKAP", 123)]]
                    self.asserted_url = url
                    return Response(url, 200, json.dumps(rows).encode(), "2026-10-13T00:00:00Z")
                return super().get(url, org, kind)
        fetcher = Finance(Budget(20, 30), fixtures=ROOT / "fixtures")
        record, _ = Agent(fetcher, fetch_financials=True).research(ORG)
        self.assertTrue(fetcher.asserted_url.endswith("/" + ORG))
        self.assertEqual(record["annual_accounts"]["figures"]["assets"]["amount"], 123)
        claim = next(c for c in record["claims"] if c["key"].startswith("financial:"))
        self.assertEqual(claim["selector"], "$[1].eiendeler.sumEiendeler")
        self.assertEqual(resolve_json_path([{},{"eiendeler":{"sumEiendeler":123}}], claim["selector"]), 123)

    def test_process_deadline_kills_hung_worker_and_recovers_complete_order(self):
        from argparse import Namespace
        real_popen = subprocess.Popen
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = Namespace(output=root/"out", report=root/"report", html=None, run_id="test-run",
                             time_budget=4.0, fixture_dir=ROOT/"fixtures")
            def hung(command, **kwargs):
                checkpoint = command[command.index("--checkpoint")+1]
                script = "import time; time.sleep(60)"
                return real_popen([sys.executable, "-c", script], **kwargs)
            started = time.monotonic()
            with patch("fjordtrace.runtime.subprocess.Popen", side_effect=hung), contextlib.redirect_stdout(io.StringIO()):
                supervise([], args, [ORG, "bad", ORG])
            self.assertLess(time.monotonic()-started, 8)
            rows = [json.loads(l) for l in args.output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["organization_number"] for r in rows], [ORG, "bad", ORG])
            self.assertTrue(all(r["status"] == "failed" for r in rows))
            self.assertTrue(json.loads(args.report.read_text())["supervisor_terminated_worker"])

    def test_official_relationships_require_exact_root_and_parent(self):
        from fjordtrace.relations import exact_group_edges
        child = read_batch(ROOT / "examples/synthetic-100.jsonl")[1]
        body = {"organisasjonsnummer": ORG, "children": [
            {"organisasjonsnummer": child, "parentOrganisasjonsnummer": ORG, "navn": "Child AS"}]}
        edges = exact_group_edges(body, ORG)
        self.assertEqual(edges[0][0]["relationship"], "registered_subsidiary")
        self.assertEqual(edges[0][1], "$.children[0]")
        body["children"][0]["parentOrganisasjonsnummer"] = child
        with self.assertRaises(ValueError):
            exact_group_edges(body, ORG)

    def test_frozen_csv_requires_acquisition_timestamp_and_archive_hash(self):
        from fjordtrace.registry_cache import load_official_snapshot, OFFICIAL
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registry.csv"
            path.write_text(f'organisasjonsnummer;navn;organisasjonsform.kode;antallAnsatte\n{ORG};Synthetic AS;AS;7\n',encoding="utf-8")
            metadata = {"source_url": OFFICIAL+"/csv", "retrieved_at": "2026-10-01T00:00:00Z",
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            sidecar = Path(str(path)+".metadata.json")
            sidecar.write_text(json.dumps(metadata))
            cache = {}
            load_official_snapshot(path, [ORG], cache)
            self.assertEqual(json.loads(cache[ORG].body)["antallAnsatte"], 7)
            metadata["sha256"] = "0"*64
            sidecar.write_text(json.dumps(metadata))
            with self.assertRaises(ValueError):
                load_official_snapshot(path, [ORG], {})

    def test_amount_tampering_fails_against_exact_source_cell(self):
        from fjordtrace.audit import run_audit
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_batch([ORG], Fetcher(Budget(100, 30), fixtures=ROOT/"fixtures"),root/"db",root/"out",fetch_financials=True)
            record = json.loads((root/"out").read_text(encoding="utf-8"))
            next(c for c in record["claims"] if c["key"].startswith("financial:"))["value"]["amount"] += 123
            (root/"out").write_text(json.dumps(record)+"\n",encoding="utf-8")
            (root/"input").write_text(ORG+"\n")
            audit = run_audit(root/"input",root/"out",root/"db")
            self.assertFalse(audit["valid"])
            self.assertTrue(any("immutable source cell" in e for e in audit["audit_errors"]))


if __name__ == "__main__":
    unittest.main()
