"""Competition-critical stress and exact-identity regression tests."""
import json
from pathlib import Path
import tempfile
import unittest
from fjordtrace.core import (Budget, Fetcher, Agent, NetworkError, Response,
                             valid_org, prefetch_registry, run_batch, read_batch)
from fjordtrace.contract import finalize
from fjordtrace.coverage import wikidata_website_candidates

ROOT = Path(__file__).resolve().parents[1]

def orgs(n):
    nums = []
    k = 90000000
    while len(nums) < n:
        s = str(k).zfill(8)
        for end in '0123456789':
            if valid_org(s + end):
                nums.append(s + end)
                break
        k += 1
    return nums

class FakeLive(Fetcher):
    """No live HTTP; the synthetic source still consumes the real request budget."""
    def __init__(self, budget):
        super().__init__(budget)
        self.kinds = []

    def get(self, url, orgnr, kind):
        if kind == 'entity' and orgnr in self.prefetched:
            return self.prefetched[orgnr]
        if not self.budget.claim(primary=kind in ('entity', 'entity_batch')):
            raise NetworkError('blocked', 'Budget exhausted')
        self.usage[orgnr] = self.usage.get(orgnr, 0) + 1
        self.kinds.append(kind)
        if kind == 'entity':
            body = {'organisasjonsnummer': orgnr, 'navn': f'SYNTHETIC {orgnr}',
                    'organisasjonsform': {'kode': 'AS'},
                    'forretningsadresse': {'adresse': ['Test Street'], 'poststed': 'TEST'}}
        elif kind == 'roles':
            body = {'rollegrupper': []}
        else:
            raise NetworkError('not_available', 'Mock endpoint missing')
        return Response(url, 200, json.dumps(body).encode(), '2026-10-12T00:00:00+00:00')

class BulkFake(FakeLive):
    def get(self, url, orgnr, kind):
        if kind != 'entity_batch':
            return super().get(url, orgnr, kind)
        if not self.budget.claim(primary=True):
            raise NetworkError('failed', 'Budget')
        from urllib.parse import urlsplit,parse_qs
        requested = parse_qs(urlsplit(url).query)['organisasjonsnummer'][0].split(',')
        rows = [{'organisasjonsnummer':o,'navn':'SYNTHETIC '+o} for o in requested]
        body = {'_embedded':{'enheter':rows},'page':{'totalPages':1}}
        return Response(url,200,json.dumps(body).encode(),'2026-10-12T00:00:00+00:00')

class WikidataFake(FakeLive):
    def get(self, url, orgnr, kind):
        if kind == 'wikidata_batch':
            if not self.budget.claim(): raise NetworkError('blocked', 'Budget')
            from urllib.parse import urlsplit, parse_qs
            query = parse_qs(urlsplit(url).query)['query'][0]
            import re
            first = re.search(r'"(\d{9})"',query).group(1)
            data = {'results':{'bindings':[{'orgnr':{'value':first},
                 'website':{'value':'https://test-company.example.org'}}]}}
            return Response(url,200,json.dumps(data).encode(),'2026-10-12T00:00:00+00:00')
        return super().get(url,orgnr,kind)

class Stress(unittest.TestCase):
    def test_1100_no_dropped_entities_when_roles_greedy(self):
        numbers = orgs(1100)
        with tempfile.TemporaryDirectory() as td:
            fake = FakeLive(Budget(max_requests=2000, seconds=50))
            report = run_batch(numbers, fake, Path(td)/'db.sqlite',Path(td)/'out.jsonl',
                               workers=32,fetch_roles=True,batch_registry=False)
            rows = [json.loads(line) for line in (Path(td)/'out.jsonl').read_text().splitlines()]
            self.assertEqual(report['input_count'],1100)
            self.assertEqual(report['output_count'],1100)
            self.assertEqual(report['profiles_with_verified_identity'],1100)
            self.assertEqual(report['outbound_requests'],2000)
            self.assertEqual(len(rows),1100)
            self.assertEqual(len(set(x['organisation_number'] for x in rows)),1100)
            self.assertEqual(report['optional_sources_skipped_budget'],200)
            self.assertTrue(all(x['run']['terminal_status']=='completed' for x in rows))
            self.assertTrue(all(x['claims'] and all(e in {v['id'] for v in x['evidence']}
                            for c in x['claims'] for e in c['evidence_ids']) for x in rows))

    def test_registry_batch_prefetch_1100_uses_11_requests(self):
        numbers=orgs(1100)
        fake=BulkFake(Budget(2000,50))
        cached=prefetch_registry(fake,numbers,chunk_size=100)
        self.assertEqual(len(cached),1100)
        self.assertEqual(fake.budget.count,11)
        result,_=Agent(fake).research(numbers[0])
        self.assertEqual(result['legal_identity']['name'],'SYNTHETIC '+numbers[0])
        self.assertEqual(fake.budget.count,12) # only roles; identity served by batch
        self.assertIn('organisasjonsnummer=',result['claims'][0]['source_url'])

    def test_wikidata_only_creates_candidate_not_published_claim(self):
        numbers=orgs(2)
        fake=WikidataFake(Budget(20,20))
        matched=wikidata_website_candidates(fake,numbers)
        self.assertEqual(len(matched),1)
        record,_=Agent(fake,crawl_web=False).research(numbers[0])
        self.assertIsNone(record['website'])
        self.assertFalse(any(c['field']=='website' for c in record['claims']))
        self.assertEqual(record['website_identity'],'wikidata_unverified_candidate')

    def test_subunits_wrong_parent_quarantined(self):
        org=orgs(1)[0]
        class WrongSub(FakeLive):
            def get(self,url,orgnr,kind):
                if kind=='subunits':
                    return Response(url,200,json.dumps({'_embedded':{'underenheter':[
                         {'organisasjonsnummer':orgs(3)[2], 'overordnetEnhet':'999999999',
                          'beliggenhetsadresse':{'adresse':['Bad Street'],'poststed':'TEST'}}]}}).encode(),'2026-10-12T00:00:00+00:00')
                return super().get(url,orgnr,kind)
        result,_=Agent(WrongSub(Budget(10,20)),fetch_subunits=True).research(org)
        self.assertFalse(any(c['key'].startswith('subunit:') for c in result['claims']))
        self.assertTrue(any(e['state']=='ambiguous' for e in result['errors']))

    def test_script_only_org_number_is_not_visible_identity_proof(self):
        org=read_batch(ROOT/'examples'/'synthetic-100.jsonl')[0]
        with tempfile.TemporaryDirectory() as td:
            fp=Path(td)/org
            fp.mkdir()
            (fp/'entity.json').write_bytes((ROOT/'fixtures'/org/'entity.json').read_bytes())
            (fp/'website.html').write_text('<h1>Company</h1><script type="application/ld+json">'
                    +json.dumps({'@type':'JobPosting','hiringOrganization':{'identifier':org},
                      'title':'Trick','datePosted':'2026-10-12','url':'https://example.org/job'})+'</script>')
            record,_=Agent(Fetcher(Budget(20,20),fixtures=Path(td)),crawl_web=True).research(org)
            self.assertEqual(record['jobs'],[])
            self.assertEqual(record['website_identity'],'ambiguous')

if __name__=='__main__':unittest.main()

class FinancialSchema(unittest.TestCase):
    def test_published_schema_paths_and_multi_year(self):
        org=orgs(1)[0]
        class FinanceFake(FakeLive):
            def get(self,url,orgnr,kind):
                if kind=='finance':
                    rows=[]
                    for year,val in [(2024,400), (2025,550)]:
                        rows.append({'virksomhet':{'organisasjonsnummer':org},
                          'regnskapsperiode':{'fraDato':f'{year}-01-01','tilDato':f'{year}-12-31'},
                          'valuta':'NOK', 'resultatregnskapResultat':{
                            'driftsresultat':{'driftsinntekter':{'sumDriftsinntekter':val,
                                                               'salgsinntekter':val-10},
                                            'driftsresultat':val-100},'aarsresultat':val-120},
                           'eiendeler':{'sumEiendeler':val*10}})
                    rows.append({'virksomhet':{'organisasjonsnummer':'999999999'},
                                 'regnskapsperiode':{'tilDato':'2025-12-31'},
                                 'eiendeler':{'sumEiendeler':999999999999}})
                    return Response(url,200,json.dumps(rows).encode(),'2026-10-12T00:00:00+00:00')
                return super().get(url,orgnr,kind)
        result,_=Agent(FinanceFake(Budget(8,20)),fetch_financials=True).research(org)
        self.assertEqual(result['annual_accounts']['figures']['revenue']['amount'],550)
        self.assertEqual(result['annual_accounts']['figures']['operating_profit']['amount'],450)
        self.assertEqual(result['annual_accounts']['figures']['net_profit']['amount'],430)
        self.assertEqual([x['period_end'] for x in result['annual_accounts']['history']],
                         ['2025-12-31','2024-12-31'])
        self.assertNotIn('999999999999',json.dumps(result['annual_accounts']))
