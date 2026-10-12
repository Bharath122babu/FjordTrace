import json
from pathlib import Path
import tempfile
import unittest
from fjordtrace.core import Budget, Fetcher, Agent, Store, read_batch, valid_org, run_batch

BASE = Path(__file__).resolve().parents[1]

class CoreTests(unittest.TestCase):
    def test_checksum(self):
        self.assertTrue(valid_org('923609016'))
        self.assertFalse(valid_org('923609017'))
        self.assertFalse(valid_org('123'))

    def test_input_formats(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'input.jsonl'
            p.write_text('{"organisasjonsnummer":"923609016"}\n{"orgnr":"923609016"}\n')
            self.assertEqual(read_batch(p), ['923609016', '923609016'])

    def test_100_complete_and_refresh_idempotence(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            inp = BASE/'examples'/'synthetic-100.jsonl'
            kwargs = dict(inputs=read_batch(inp), dbfile=base/'test.sqlite3', output=base/'out.jsonl',
                          workers=10, crawl_web=True, fetch_roles=True, fetch_financials=True)
            s = run_batch(fetcher=Fetcher(Budget(2000,120), fixtures=BASE/'fixtures'), **kwargs)
            self.assertEqual(s['output_count'], 100)
            self.assertEqual(s['status_counts']['available'], 100)
            rows = [json.loads(s) for s in (base/'out.jsonl').read_text().splitlines()]
            self.assertEqual(len(rows), 100)
            self.assertTrue(all(len(row['claims']) >= 4 for row in rows))
            self.assertTrue(all(all(c['source_url'] and c['snapshot_id'] and c['retrieved_at'] for c in row['claims']) for row in rows))
            first = rows[0]
            self.assertTrue(first['annual_accounts']['figures'])
            self.assertTrue(first['jobs'])
            self.assertTrue(first['public_activity'])
            run_batch(fetcher=Fetcher(Budget(2000,120), fixtures=BASE/'fixtures'), **kwargs)
            rows2 = [json.loads(s) for s in (base/'out.jsonl').read_text().splitlines()]
            self.assertTrue(all(not row['refresh']['changes'] for row in rows2))

    def test_wrong_company_finances_never_published(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            org = read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
            folder = p/org
            folder.mkdir()
            (folder/'entity.json').write_bytes((BASE/'fixtures'/org/'entity.json').read_bytes())
            (folder/'finance.json').write_text(json.dumps([{'virksomhet': {'organisasjonsnummer':'999999999'}, 'regnskapsperiode': {'tilDato':'2025-12-31'}, 'eiendeler':{'sumEiendeler':999999999999}}]))
            result, _ = Agent(Fetcher(Budget(8,20),fixtures=p),fetch_financials=True).research(org)
            self.assertIsNone(result['annual_accounts']['figures'])
            self.assertFalse(any(x['key'].startswith('financial:') for x in result['claims']))
            self.assertTrue(any(x['state']=='ambiguous' for x in result['errors']))

    def test_website_without_org_number_not_published_as_job(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            org = read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
            folder = p/org
            folder.mkdir()
            for kind in ['entity.json']:
                (folder/kind).write_bytes((BASE/'fixtures'/org/kind).read_bytes())
            (folder/'website.html').write_text('<script type="application/ld+json">{"@type":"JobPosting","title":"Wrong","datePosted":"2026-10-12"}</script>')
            result, _ = Agent(Fetcher(Budget(8,20),fixtures=p),crawl_web=True).research(org)
            self.assertFalse(result['jobs'])

    def test_changed_registry_value_creates_revision_and_keeps_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            org = read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
            fixtures = p/'fixtures'
            f = fixtures/org
            f.mkdir(parents=True)
            src = json.loads((BASE/'fixtures'/org/'entity.json').read_text())
            (f/'entity.json').write_text(json.dumps(src))
            db = Store(p/'test.db')
            a = Agent(Fetcher(Budget(2,20),fixtures=fixtures))
            result, raw = a.research(org)
            db.commit(result,raw)
            src['navn'] = 'Renamed Synthetic Test Company'
            (f/'entity.json').write_text(json.dumps(src))
            result2, raw2 = a.research(org)
            changes = db.commit(result2,raw2)
            self.assertTrue(any(c['field']=='legal_identity' and c['key']=='name' and c['change_type']=='updated' for c in changes))
            n = db.db.execute('SELECT count(*) FROM snapshots WHERE organization_number=?',(org,)).fetchone()[0]
            self.assertEqual(n, 2)
            db.close()

if __name__ == '__main__':
    unittest.main()

class FailureTests(unittest.TestCase):
    def test_missing_fixture_returns_terminal_state(self):
        org = read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
        with tempfile.TemporaryDirectory() as d:
            r, _ = Agent(Fetcher(Budget(2,10),fixtures=Path(d))).research(org)
            self.assertEqual(r['status'], 'not_available')
            self.assertTrue(r['errors'])
            self.assertEqual(r['availability']['legal_identity'], 'not_available')

    def test_wrong_company_register_entity_cannot_publish_any_claim(self):
        org = read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
        with tempfile.TemporaryDirectory() as d:
            fp=Path(d)/org
            fp.mkdir()
            (fp/'entity.json').write_text('{"organisasjonsnummer":"900000014","navn":"WRONG COMPANY AS"}')
            r,_ = Agent(Fetcher(Budget(2,10),fixtures=Path(d))).research(org)
            self.assertEqual(r['status'],'ambiguous')
            self.assertEqual(r['claims'],[])

    def test_budget_never_exceeded(self):
        b=Budget(max_requests=3,seconds=20)
        self.assertEqual([b.claim() for _ in range(5)],[True, True, True, False, False])
        self.assertEqual(b.count,3)

    def test_erasure_purges_history(self):
        org=read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
        with tempfile.TemporaryDirectory() as d:
            db=Store(Path(d)/'db.sqlite')
            r,raw=Agent(Fetcher(Budget(3,30),fixtures=BASE/'fixtures')).research(org)
            db.commit(r,raw)
            self.assertGreater(db.db.execute('SELECT COUNT(*) FROM claims').fetchone()[0],0)
            gone={'organization_number':org,'legal_erasure':True,'source_snapshots':[], 'refresh':{'checked_at':'2026-10-12T00:00:00+00:00'}}
            db.commit(gone,[])
            for name in ('claims','snapshots','change_log'):
                self.assertEqual(db.db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0],0)
            db.close()

class RefreshRemovalTests(unittest.TestCase):
    def test_successfully_observed_missing_role_retires_prior_role(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            org=read_batch(BASE/'examples'/'synthetic-100.jsonl')[0]
            folder=root/org
            folder.mkdir(parents=True)
            for f in ('entity.json','roles.json'):
                (folder/f).write_bytes((BASE/'fixtures'/org/f).read_bytes())
            store=Store(root/'store.sqlite')
            a=Agent(Fetcher(Budget(3,20),fixtures=root),fetch_roles=True)
            first,raw=a.research(org)
            store.commit(first,raw)
            (folder/'roles.json').write_text('{"rollegrupper":[]}')
            second,raw2=a.research(org)
            changes=store.commit(second,raw2)
            self.assertTrue(any(c['field']=='leadership' and c['change_type']=='removed' for c in changes))
            store.close()
