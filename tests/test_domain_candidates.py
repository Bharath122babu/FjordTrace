"""Domain hypotheses must never bypass independent legal identity evidence."""
import json
import unittest
from fjordtrace.core import Agent, Budget, Fetcher, Response, NetworkError
from fjordtrace.coverage import legal_name_domain_candidate

ORG='998477204'
OTHER='998499526'


class FakeSite(Fetcher):
    def __init__(self, visible):
        super().__init__(Budget(30,30))
        self.visible=visible
        self.visited=[]
    def get(self,url,org,kind,**kwargs):
        self.visited.append((url,kind))
        if kind=='entity':
            return Response(url,200,json.dumps({'organisasjonsnummer':ORG,'navn':'Sample Company AS'}).encode(),
                            '2026-10-15T00:00:00+00:00')
        if url.endswith('/robots.txt'):
            return Response(url,200,b'User-agent: *\nAllow: /\n','2026-10-15T00:00:00+00:00','text/plain')
        return Response(url,200,('<h1>Sample company</h1><footer>'+self.visible+'</footer>').encode(),
                        '2026-10-15T00:00:00+00:00','text/html')


class DomainCandidateTests(unittest.TestCase):
    def test_bounded_normalization_not_url_interpretation(self):
        self.assertEqual(legal_name_domain_candidate('Øy & Ås AS')['url'],'https://oyas.no/')
        for value in [None,'AS','123456','http://evil.example','a'*64,'未知有限公司']:
            self.assertIsNone(legal_name_domain_candidate(value),value)

    def test_disabled_feature_does_not_probe_a_guessed_site(self):
        f=FakeSite(ORG)
        r,_=Agent(f,crawl_web=True,fetch_roles=False).research(ORG)
        self.assertFalse(any(kind=='website' for _,kind in f.visited))
        self.assertNotIn('website_candidate',r)

    def test_name_alone_and_wrong_entity_never_publish(self):
        for visible in ['Sample Company AS',OTHER,ORG+' '+OTHER]:
            f=FakeSite(visible)
            r,_=Agent(f,crawl_web=True,fetch_roles=False,domain_candidates=True).research(ORG)
            self.assertNotEqual(r['website_identity'],'exact_org_number_visible')
            self.assertFalse(any(c['field']=='website' for c in r['claims']))

    def test_exact_visible_identity_is_separate_from_hypothesis(self):
        f=FakeSite('Org nr '+ORG)
        r,_=Agent(f,crawl_web=True,fetch_roles=False,domain_candidates=True).research(ORG)
        self.assertEqual(r['website_identity'],'exact_org_number_visible')
        self.assertEqual(r['website_candidate']['publication_evidence'],False)
        web=[c for c in r['claims'] if c['field']=='website']
        self.assertTrue(any(c['key']=='verified_site_identity' for c in web))
        self.assertFalse(any(c['key']=='registry_declared_website' for c in web))
        self.assertTrue(all(c['source_url'].startswith('https://samplecompany.no/') for c in web))

    def test_robots_www_alias_requires_its_own_robots_and_exact_proof(self):
        class Alias(FakeSite):
            def get(self,url,org,kind,**kwargs):
                if url=='https://samplecompany.no/robots.txt':
                    self.visited.append((url,kind))
                    e=NetworkError('blocked','Alias needs separate verification')
                    e.redirect_candidate='https://www.samplecompany.no/robots.txt'
                    raise e
                return super().get(url,org,kind,**kwargs)
        for visible, expected in [(ORG,True),(OTHER,False)]:
            f=Alias(visible)
            r,_=Agent(f,crawl_web=True,fetch_roles=False,domain_candidates=True).research(ORG)
            self.assertEqual(r['website_identity']=='exact_org_number_visible',expected)
            self.assertIn(('https://www.samplecompany.no/robots.txt','robots'),f.visited)
            self.assertIn(('https://www.samplecompany.no/','website'),f.visited)
            self.assertNotIn(('https://www.samplecompany.no/robots.txt','website'),f.visited)

    def test_two_paths_resolving_to_same_page_reuse_immutable_snapshot(self):
        class Canonical(FakeSite):
            def get(self,url,org,kind,**kwargs):
                response=super().get(url,org,kind,**kwargs)
                if kind=='website':
                    response.url='https://samplecompany.no/'
                    response.body=b'<h1>Brand only</h1><a href="/contact">Contact</a>'
                return response
        f=Canonical('')
        r,raw=Agent(f,crawl_web=True,fetch_roles=False,domain_candidates=True).research(ORG)
        self.assertIn(('https://samplecompany.no/contact','website'),f.visited)
        ids=[ev['snapshot_id'] for ev in r['source_snapshots']]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(len(raw),len({sid for sid,_ in raw}))
        self.assertFalse(any(c['field']=='website' for c in r['claims']))


if __name__=='__main__':unittest.main()
