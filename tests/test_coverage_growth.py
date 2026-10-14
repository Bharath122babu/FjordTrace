"""Coverage gains must preserve exact employers, source dates and source quotas."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fjordtrace.core import Budget, Fetcher, Response, Agent, run_batch, read_batch
from fjordtrace.coverage import source_caps, wikidata_website_candidates
from fjordtrace.nav_jobs import extract_job, safe_feed_url, prefetch_jobs
from fjordtrace.audit import run_audit
from fjordtrace.safe_transport import fetch, UnsafeDestination
from fjordtrace.siteintel import parse_page, site_publisher

ROOT = Path(__file__).resolve().parents[1]
ORG = read_batch(ROOT/'examples/synthetic-100.jsonl')[0]
UID = '3766c182-7df9-47b6-8ba6-bdcdb8be4c33'
NOW = dt.datetime.now(dt.timezone.utc)


def vacancy(org=ORG):
    return {'uuid': UID, 'status': 'ACTIVE', 'json': {'uuid': UID,
        'published': (NOW-dt.timedelta(days=1)).isoformat(),
        'expires': (NOW+dt.timedelta(days=14)).isoformat(),
        'title': 'Software engineer', 'employer': {'orgnr': org}}}


class CoverageGrowth(unittest.TestCase):
    def test_one_missing_role_does_not_strand_other_family_request_slots(self):
        orgs=read_batch(ROOT/'evaluation/live-1500.jsonl')
        f=Fetcher(Budget(2000,100))
        for org in orgs:
            f.prefetched[org]=Response('https://data.brreg.no',200,b'{"navn":"Example AS"}',NOW.isoformat())
        f.prefetched_roles={org:None for org in orgs[1:]}
        caps=source_caps(f,orgs,1969,financials=True,roles=True,subunits=True,
                         crawl_web=True,domain_candidates=True,site_pages=4,filing_years=False,groups=False)
        self.assertEqual(caps['roles'],1)
        self.assertEqual(sum(caps.values()),1969)
        self.assertEqual(caps['subunits'],295)

    def test_declared_site_runs_before_hypothesis_without_changing_output_order(self):
        from fjordtrace.core import NetworkError
        orgs=read_batch(ROOT/'examples/synthetic-100.jsonl')[:2]
        class Ordered(Fetcher):
            def __init__(self):super().__init__(Budget(100,30));self.visited=[]
            def get(self,url,org,kind,**kwargs):
                if kind=='entity':self.visited.append(org);return self.prefetched[org]
                raise NetworkError('blocked','No website source in this scheduling test')
        f=Ordered()
        for i,org in enumerate(orgs):
            obj={'organisasjonsnummer':org,'navn':'Example '+str(i)+' AS'}
            if i==1:obj['hjemmeside']='https://declared.example/'
            f.prefetched[org]=Response('https://data.brreg.no/enhetsregisteret/api/enheter/'+org,200,json.dumps(obj).encode(),NOW.isoformat())
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);run_batch(orgs,f,p/'db',p/'output',workers=1,crawl_web=True,
                domain_candidates=True,fetch_roles=False,batch_registry=False)
            rows=[json.loads(l) for l in (p/'output').read_text().splitlines()]
            self.assertEqual(f.visited,list(reversed(orgs)))
            self.assertEqual([r['organization_number'] for r in rows],orgs)
            self.assertFalse(any(c['key']=='verified_site_identity' for r in rows for c in r['claims']))

    def test_shared_candidate_page_has_company_scoped_immutable_snapshots(self):
        numbers = read_batch(ROOT/'examples/synthetic-100.jsonl')[:2]
        class SharedSite(Fetcher):
            def get(self,url,org,kind,**kw):
                if kind == 'entity':
                    return Response(url,200,json.dumps({'organisasjonsnummer':org,'navn':'Company '+org,
                        'hjemmeside':'https://shared.example/'}).encode(),NOW.isoformat())
                return Response('https://shared.example/',200,b'<h1>Shared group brand</h1>',NOW.isoformat(),'text/html')
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'input').write_text('\n'.join(numbers)+'\n')
            run_batch(numbers,SharedSite(Budget(100,30),fixtures=ROOT/'fixtures'),p/'db',p/'output',
                      crawl_web=True,fetch_roles=False)
            a=run_audit(p/'input',p/'output',p/'db')
            self.assertTrue(a['valid'],a['audit_errors'])
            rows=[json.loads(l) for l in (p/'output').read_text().splitlines()]
            ids=[next(ev['snapshot_id'] for ev in r['source_snapshots'] if ev['source_type']=='company_website') for r in rows]
            self.assertNotEqual(*ids)
    def test_live_nav_schema_and_conflicting_payloads(self):
        obj = vacancy()
        obj['ad_content'] = obj.pop('json')
        self.assertIsNotNone(extract_job(obj, ORG, NOW))
        obj['json'] = {'title':'Different payload'}
        self.assertIsNone(extract_job(obj, ORG, NOW))

    def test_registered_subunit_requires_exact_official_parent(self):
        child = read_batch(ROOT/'examples/synthetic-100.jsonl')[1]
        obj = vacancy(child)
        unit = {'organisasjonsnummer':child,'overordnetEnhet':ORG}
        self.assertIsNone(extract_job(obj, ORG, NOW))
        job = extract_job(obj, ORG, NOW, subunit=unit)
        self.assertEqual(job['employer_orgnr'],child)
        self.assertEqual(job['legal_orgnr'],ORG)
        self.assertEqual(job['employer_relationship'],'official_registered_subunit')
        self.assertIsNone(extract_job(obj, ORG, NOW, subunit={**unit,'overordnetEnhet':child}))
    def test_publisher_origin_corroboration_never_overrides_wrong_identifier(self):
        self.assertTrue(site_publisher({'name':'Brand','url':'https://example.org/'},ORG,'Legal AS','https://example.org/news/item'))
        self.assertFalse(site_publisher({'identifier':'999999999','url':'https://example.org/'},ORG,'Legal AS','https://example.org/news/item'))
        self.assertFalse(site_publisher({'url':'https://another.example/'},ORG,'Legal AS','https://example.org/news/item'))
    def test_wrong_employer_expired_inactive_future_vacancies_abstain(self):
        self.assertIsNotNone(extract_job(vacancy(), ORG, NOW))
        for field, value in [('status', 'INACTIVE'), ('orgnr', '999999999'),
            ('expires', (NOW-dt.timedelta(seconds=1)).isoformat()),
            ('published', (NOW+dt.timedelta(days=1)).isoformat())]:
            obj = vacancy()
            if field == 'status': obj[field] = value
            elif field == 'orgnr': obj['json']['employer'][field] = value
            else: obj['json'][field] = value
            self.assertIsNone(extract_job(obj, ORG, NOW), field)

    def test_custom_authorization_cannot_leave_nav_host(self):
        self.assertRaises(UnsafeDestination, fetch, 'https://example.org', headers={'Authorization':'Bearer test'})
        self.assertRaises(UnsafeDestination, fetch, 'https://pam-stilling-feed.nav.no/api/v1/feed', headers={'Authorization':'bad\nheader'})
        self.assertRaises(ValueError, safe_feed_url, 'https://evil.example/api/v1/feed')

    def test_redirect_hop_cannot_exceed_request_budget(self):
        from fjordtrace.core import NetworkError
        calls = []
        class Connection:
            def request(self,*a,**kw): calls.append(a)
            def getresponse(self): return self
            status = 302
            def getheader(self, name, default=None): return '/next' if name == 'Location' else default
            def close(self): pass
        f = Fetcher(Budget(1,30))
        self.assertTrue(f.budget.claim(kind='website'))
        with patch('fjordtrace.safe_transport.safe_addresses',return_value=('1.1.1.1',)), patch('fjordtrace.safe_transport._PinnedConnection',return_value=Connection()):
            self.assertRaises(NetworkError, fetch, 'https://example.org/',
                reserve_redirect=lambda url: f.reserve_redirect(url, ORG, 'website'))
        self.assertEqual(len(calls),1)
        self.assertEqual(f.budget.count,1)

    def test_site_footer_after_large_script_is_still_parsed(self):
        _, visible = parse_page('<script>'+('x'*900000)+'</script><footer>Org nr '+ORG+'</footer>')
        self.assertIn(ORG, visible)
        self.assertNotIn('xxxx', visible)

    def test_demand_caps_reserve_finance_without_exceeding_budget(self):
        f = Fetcher(Budget(2000, 100))
        orgs = read_batch(ROOT/'evaluation/live-1100.jsonl')
        for org in orgs:
            f.prefetched[org] = Response('https://data.brreg.no',200,json.dumps({'navn':org}).encode(),NOW.isoformat())
        caps = source_caps(f, orgs, 1989, financials=True, roles=True, subunits=True,
                           crawl_web=True, site_pages=4, filing_years=False, groups=False)
        self.assertEqual(caps['finance'],1100)
        self.assertEqual(caps['site'],0)
        self.assertLessEqual(sum(caps.values()),1989)

    def test_nav_jobs_publish_without_website_but_remain_source_auditable(self):
        f = Fetcher(Budget(200, 30), fixtures=ROOT/'fixtures')
        f.nav_feed_report = {'complete_population_scan':False}
        f.prefetched_jobs[ORG] = [Response('https://pam-stilling-feed.nav.no/api/v1/feedentry/'+UID,200,
                                         json.dumps(vacancy()).encode(), NOW.isoformat())]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p/'input').write_text(ORG+'\n')
            run_batch([ORG], f, p/'db', p/'output', crawl_web=False)
            row = json.loads((p/'output').read_text())
            self.assertEqual(len(row['jobs']),1)
            self.assertNotEqual(row['website_identity'],'exact_org_number_visible')
            self.assertTrue(run_audit(p/'input',p/'output',p/'db')['valid'])
            row['claims'][-1]['value']['title'] = 'Tampered title'
            (p/'output').write_text(json.dumps(row)+'\n')
            self.assertFalse(run_audit(p/'input',p/'output',p/'db')['valid'])

    def test_subunit_job_end_to_end_retains_both_identifiers_and_evidence(self):
        from fjordtrace.core import REG
        child = read_batch(ROOT/'examples/synthetic-100.jsonl')[1]
        obj = vacancy(child)
        obj['ad_content'] = obj.pop('json')
        f = Fetcher(Budget(200,30), fixtures=ROOT/'fixtures')
        f.nav_feed_report = {'complete_population_scan':False}
        f.prefetched_jobs[ORG] = [Response('https://pam-stilling-feed.nav.no/api/v1/feedentry/'+UID,200,
            json.dumps(obj).encode(), NOW.isoformat())]
        f.prefetched_job_links[UID] = Response(REG+'/underenheter/'+child,200,
            json.dumps({'organisasjonsnummer':child,'overordnetEnhet':ORG}).encode(),NOW.isoformat())
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp);(p/'input').write_text(ORG+'\n')
            run_batch([ORG],f,p/'db',p/'output',crawl_web=False)
            row = json.loads((p/'output').read_text())
            self.assertEqual(row['jobs'][0]['legal_orgnr'],ORG)
            self.assertEqual(row['jobs'][0]['employer_orgnr'],child)
            self.assertEqual(len(row['claims'][-1]['evidence_ids']),2)
            self.assertTrue(run_audit(p/'input',p/'output',p/'db')['valid'])
            row['claims'][-1]['value']['legal_orgnr'] = child
            (p/'output').write_text(json.dumps(row)+'\n')
            self.assertFalse(run_audit(p/'input',p/'output',p/'db')['valid'])

    def test_feed_name_match_is_only_a_candidate_and_stale_index_cannot_publish(self):
        class Feed(Fetcher):
            def get(self, url, org, kind, **kwargs):
                if kind == 'nav_token': body = b'Current public token:\neyJtest.test.test'
                elif kind == 'nav_index':
                    body = json.dumps({'items':[{'url':'/api/v1/feedentry/'+UID,
                        'date_modified':(NOW-dt.timedelta(hours=1)).isoformat(),
                        '_feed_entry':{'uuid':UID,'status':'ACTIVE','businessName':'Exact AS'}}],
                        'next_url':None}).encode()
                else: body = json.dumps(vacancy('999999999')).encode()
                return Response(url,200,body,NOW.isoformat())
        f = Feed(Budget(2000, 100))
        f.prefetched[ORG] = Response('https://data.brreg.no',200,b'{"navn":"Exact AS"}',NOW.isoformat())
        with patch.dict('os.environ', {'NAV_FEED_TOKEN':''}): prefetch_jobs(f,[ORG])
        self.assertEqual(f.nav_feed_report['detail_requests'],1)
        self.assertEqual(f.prefetched_jobs,{})


if __name__ == '__main__': unittest.main()
