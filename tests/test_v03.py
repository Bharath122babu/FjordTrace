"""Adversarial regressions; safe transport is mocked, never touches public services."""
import json
import socket
import tempfile
import unittest
from pathlib import Path
from fjordtrace.core import Agent, Budget, Fetcher, Response, Store, read_batch, run_batch
from fjordtrace.safe_transport import validate_url, safe_addresses, UnsafeDestination
from fjordtrace.audit import run_audit
from fjordtrace.siteintel import orgs_in_visible

ROOT=Path(__file__).resolve().parents[1]
ORG=read_batch(ROOT/'examples'/'synthetic-100.jsonl')[0]
HOME=f'https://demo-{ORG}.invalid'

def ld(kind, **kw):
    return '<script type="application/ld+json">' + json.dumps({'@type':kind,**kw}) + '</script>'

class Pages(Fetcher):
    def __init__(self, pages):
        super().__init__(Budget(250,40),fixtures=ROOT/'fixtures')
        self.pages=pages
    def get(self,url, org, kind):
        if kind=='website':
            html=self.pages.get(url)
            if html is None:
                from fjordtrace.core import NetworkError
                raise NetworkError('not_available','Missing verified page')
            return Response(url,200,html.encode(),'2026-10-12T00:00:00+00:00','text/html')
        return super().get(url,org,kind)

class DomainSafety(unittest.TestCase):
    def test_non_public_urls_rejected(self):
        for url in ['http://example.org','https://127.0.0.1','https://user:password@example.org',
                    'https://localhost/','https://example.org:444','https://example.org@localhost/path']:
            try: validate_url(url)
            except UnsafeDestination: continue
            if '127.0.0.1' in url: continue # IP blocked on resolution instead
            self.fail(url)
        self.assertRaises(UnsafeDestination,safe_addresses,'anything',lambda *a,**k:[(0,0,0,'',('192.168.1.2',443))])
        self.assertRaises(UnsafeDestination,safe_addresses,'anything',lambda *a,**k:[(0,0,0,'',('1.1.1.1',443)),(0,0,0,'',('127.0.0.1',443))])
        self.assertEqual(safe_addresses('anything',lambda *a,**k:[(0,0,0,'',('1.1.1.1',443))]),('1.1.1.1',))

    def test_explicit_site_only_matching_orgnumber(self):
        self.assertEqual(orgs_in_visible('Org nr ' + ORG), {ORG})
        self.assertFalse(orgs_in_visible('ID:'+ORG+'1'))

class CompanySourceGate(unittest.TestCase):
    def test_contact_proof_then_verified_careers_and_news(self):
        job=ld('JobPosting',title='Cloud Infrastructure Engineer',datePosted='2026-10-01',url=HOME+'/jobs/cloud',
               hiringOrganization={'identifier':ORG})
        story=ld('NewsArticle',headline='New verified research centre',datePublished='2026-10-02',url=HOME+'/news/research',
                 publisher={'taxID':ORG})
        pages={HOME:'<h1>Welcome</h1><a href="/contact">Contact</a><a href="/careers">Careers</a><a href="/news">News</a>',
              HOME+'/contact':'<p>Our registered number '+ORG+'</p>',
              HOME+'/careers':'<h1>Careers</h1>'+job,
              HOME+'/news':'<h1>News</h1>'+story}
        out,raw=Agent(Pages(pages),crawl_web=True,site_pages=4).research(ORG)
        self.assertEqual(out['website_identity'],'exact_org_number_visible')
        self.assertEqual(len(out['jobs']),1)
        self.assertEqual(len(out['public_activity']),1)
        self.assertEqual(out['site_crawl']['pages_fetched'],4)
        self.assertTrue(any(c['source_url'].endswith('/news') for c in out['claims'] if c['field']=='public_activity'))

    def test_group_website_conflict_blocks_external_claims(self):
        from fjordtrace.core import valid_org
        alt=next(x for x in read_batch(ROOT/'examples'/'synthetic-100.jsonl') if x!=ORG)
        pages={HOME:'<p>Group registration '+ORG+' '+alt+'</p>'+ld('JobPosting', title='Wrong Group Job',datePosted='2026-10-01',hiringOrganization={'identifier':ORG})}
        out,_=Agent(Pages(pages),crawl_web=True).research(ORG)
        self.assertEqual(out['jobs'],[])
        self.assertEqual(out['website_identity'],'ambiguous_multiple_org_numbers')

    def test_cross_company_job_not_published_even_on_verified_site(self):
        alt=next(x for x in read_batch(ROOT/'examples'/'synthetic-100.jsonl') if x!=ORG)
        pages={HOME:'<p>'+ORG+'</p>'+ld('JobPosting',title='Unrelated Job',datePosted='2026-10-01',url=HOME+'/job1',hiringOrganization={'identifier':alt})}
        out,_=Agent(Pages(pages),crawl_web=True).research(ORG)
        self.assertFalse(out['jobs'])

    def test_failed_later_website_refresh_retains_past_web_claims(self):
        pages={HOME:'<p>'+ORG+'</p>'}
        with tempfile.TemporaryDirectory() as tmp:
            st=Store(Path(tmp)/'db.sqlite')
            a=Agent(Pages(pages),crawl_web=True)
            first,raw=a.research(ORG)
            st.commit(first,raw)
            pages.clear()
            second,raw=a.research(ORG)
            diff=st.commit(second,raw)
            self.assertFalse(any(x['field']=='website' and x['change_type']=='removed' for x in diff))
            st.close()

class Audits(unittest.TestCase):
    def test_synthetic_integrity_run_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            inp=ROOT/'examples'/'synthetic-100.jsonl'
            db=p/'test.sqlite3'
            out=p/'result.jsonl'
            run_batch(read_batch(inp),Fetcher(Budget(2000,120),fixtures=ROOT/'fixtures'),db,out,
                      workers=12,crawl_web=True,fetch_financials=True,fair_share=True)
            r=run_audit(inp,out,db)
            self.assertTrue(r['valid'],r['audit_errors'][:5])
            records=[json.loads(x) for x in out.read_text().splitlines()]
            records[0]['claims'][0]['content_sha256']='f'*64
            out.write_text(''.join(json.dumps(r)+'\n' for r in records))
            r=run_audit(inp,out,db)
            self.assertFalse(r['valid'])
            self.assertGreater(r['audit_error_count'],0)

class Planner(unittest.TestCase):
    def test_family_quotas_and_core_reservations(self):
        b=Budget(10,20)
        b.reserve_core(3)
        b.set_family_caps({'site':2,'roles':2})
        self.assertTrue(b.claim(kind='site'))
        self.assertTrue(b.claim(kind='robots'))
        self.assertFalse(b.claim(kind='website'))
        self.assertTrue(b.claim(kind='roles'))
        self.assertTrue(b.claim(kind='roles'))
        self.assertFalse(b.claim(kind='roles'))
        for _ in range(3): self.assertTrue(b.claim(primary=True,kind='entity'))
        self.assertLessEqual(b.count,10)

if __name__=='__main__':unittest.main()

class CoverageEvaluation(unittest.TestCase):
    def test_field_recall_weights_and_wrong_company_gate(self):
        from fjordtrace.benchmark import score,compare
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            gold=base/'gold.jsonl'
            result=base/'result.jsonl'
            g={'organisation_number':ORG, 'verified_claims':[
                 {'field':'jobs','key':'job:a','value':{'title':'A'}},
                 {'field':'jobs','key':'job:b','value':{'title':'B'}}],
                'material_wrong_claims':[{'field':'jobs','key':'job:wrong','value':{'title':'Wrong'}}]}
            gold.write_text(json.dumps(g)+'\n')
            result.write_text(json.dumps({'organisation_number':ORG,'claims':[g['verified_claims'][0]]})+'\n')
            rated=score(gold,result)
            self.assertEqual(rated['per_family']['jobs']['weighted_coverage'],.85)
            self.assertFalse(rated['material_wrong_claims'])
            self.assertFalse(compare(rated,rated)['promote'])
            result.write_text(json.dumps({'organisation_number':ORG,'claims':g['verified_claims']+[g['material_wrong_claims'][0]]})+'\n')
            rated2=score(gold,result)
            self.assertFalse(compare(rated,rated2)['promote'])
            self.assertEqual(len(rated2['material_wrong_claims']),1)

class LocalRegistryCache(unittest.TestCase):
    def test_cache_only_accepts_dated_official_exact_entity_rows(self):
        from fjordtrace.registry_cache import load_official_snapshot,OFFICIAL
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/'brreg.jsonl'
            valid={"organisasjonsnummer":ORG,"navn":"VERIFIED TEST AS",
                   "_cache_source_url":OFFICIAL,"_cache_retrieved_at":"2026-10-01T08:00:00+00:00"}
            invalid={**valid,'_cache_source_url':'https://malicious.example.com'}
            f.write_text(json.dumps(invalid)+'\n'+json.dumps(valid)+'\n')
            cache={}
            report=load_official_snapshot(f,[ORG],cache)
            self.assertEqual(report['verified_records_loaded'],1)
            self.assertEqual(json.loads(cache[ORG].body)['navn'],'VERIFIED TEST AS')
            self.assertNotIn('_cache_source_url',json.loads(cache[ORG].body))

class RefreshCompleteness(unittest.TestCase):
    def test_failed_subunit_refresh_does_not_infer_closure(self):
        from fjordtrace.core import company_envelope,make_claim
        ev={'url':'https://data.brreg.no/enhetsregisteret/api/underenheter','retrieved_at':'2026-10-12T00:00:00+00:00',
            'snapshot_id':'source123','content_sha256':'abc'}
        with tempfile.TemporaryDirectory() as td:
            st=Store(Path(td)/'db.sqlite')
            before=company_envelope(ORG)
            before['claims']=[make_claim('workplaces','subunit:999000001',{'address':'Address A'},ev,'$.subunit')]
            before['source_snapshots']=[ev]
            before['observed_fields']=['workplaces']
            before['subunits_complete']=True
            st.commit(before,[('source123',b'hello')])
            after=company_envelope(ORG)
            after['observed_fields']=['workplaces']
            after['subunits_complete']=False
            changes=st.commit(after,[])
            self.assertFalse(any(e['change_type']=='removed' for e in changes))
            st.close()

class Feed(unittest.TestCase):
    def test_dated_rss_only_same_origin(self):
        from fjordtrace.siteintel import extract_rss
        from fjordtrace.core import make_claim,company_envelope
        xml='''<rss version="2.0"><channel><item><title>Major company launch</title>
          <link>https://demo.example.org/news/launch</link><pubDate>Mon, 05 Oct 2026 10:00:00 GMT</pubDate></item>
          <item><title>Other article</title><link>https://outsider.org/news/claim</link>
          <pubDate>Mon, 05 Oct 2026 10:00:00 GMT</pubDate></item></channel></rss>'''
        e={'url':'https://demo.example.org/feed.xml','retrieved_at':'2026-10-12T00:00:00+00:00',
            'snapshot_id':'123','content_sha256':'abc'}
        out=company_envelope(ORG)
        claim=lambda field,key,value,ev,sel,period=None: out['claims'].append(make_claim(field,key,value,ev,sel,period))
        extract_rss(xml,e['url'],e,ORG,out,claim)
        self.assertEqual(len(out['public_activity']),1)
        self.assertEqual(out['public_activity'][0]['published'],'2026-10-05')
