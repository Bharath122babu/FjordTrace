"""Larger NAV pages must keep credentials, pagination and employer proof bounded."""
import datetime as dt
import json
import unittest
from unittest.mock import patch
from fjordtrace.core import Budget, Fetcher, Response
from fjordtrace.nav_jobs import safe_feed_url, feed_page_url, candidate_index, candidate_business, prefetch_jobs, employer_site

ORG='998477204'
UID='3766c182-7df9-47b6-8ba6-bdcdb8be4c33'
NOW=dt.datetime.now(dt.timezone.utc)


class NavDiscoveryTests(unittest.TestCase):
    def test_query_allowlist_cannot_redirect_credentials_or_exceed_page_cap(self):
        self.assertEqual(feed_page_url('/api/v1/feed/'+UID),
                         'https://pam-stilling-feed.nav.no/api/v1/feed/'+UID+'?pageSize=2000')
        for path in ['/api/v1/feed?pageSize=2001','/api/v1/feed?pageSize=2000&pageSize=1',
                     '/api/v1/feed?token=secret','/api/v1/feed/../publicToken',
                     '//evil.example/api/v1/feed','/api/v1/feed-malicious',
                     '/api/v1/feed?pageSize=0']:
            self.assertRaises(ValueError,safe_feed_url,path)
        self.assertRaises(ValueError,safe_feed_url,'/api/v1/feedentry/'+UID+'?pageSize=1',entry=True)

    def test_branch_names_are_detail_candidates_but_lookalikes_are_not(self):
        index=candidate_index({'Sample Company AS','Exact AS'})
        for name in ['Sample Company','Sample Company AS avd Oslo','Exact AS']:
            self.assertTrue(candidate_business(name,index),name)
        for name in ['Sample Companyish AS','Unrelated Company','Exact match']:
            self.assertFalse(candidate_business(name,index),name)

    def test_pagination_keeps_page_size_and_latest_inactive_record_wins(self):
        class Fake(Fetcher):
            def __init__(self):
                super().__init__(Budget(2000,900));self.urls=[];self.pages=0
            def get(self,url,org,kind,**kwargs):
                self.urls.append(url)
                if kind=='nav_token': body=b'eyJtest.test.test'
                else:
                    self.pages+=1
                    item={'url':'/api/v1/feedentry/'+UID,
                          'date_modified':(NOW-dt.timedelta(hours=3-self.pages)).isoformat(),
                          '_feed_entry':{'uuid':UID,'businessName':'Sample Company avd Oslo',
                                         'status':'ACTIVE' if self.pages==1 else 'INACTIVE'}}
                    body=json.dumps({'items':[item],'next_url':'/api/v1/feed/'+UID if self.pages==1 else None}).encode()
                return Response(url,200,body,NOW.isoformat())
        f=Fake();f.prefetched[ORG]=Response('https://data.brreg.no',200,b'{"navn":"Sample Company AS"}',NOW.isoformat())
        with patch.dict('os.environ',{'NAV_FEED_TOKEN':''}):prefetch_jobs(f,[ORG])
        self.assertEqual(f.nav_feed_report['feed_entries_observed'],2)
        self.assertEqual(f.nav_feed_report['unique_ads_observed'],1)
        self.assertEqual(f.nav_feed_report['detail_requests'],0)
        self.assertFalse(f.prefetched_jobs)
        self.assertTrue(all(u.endswith('pageSize=2000') for u in f.urls if '/api/v1/feed' in u))

    def test_employer_urls_are_candidates_and_reject_credentials_and_local_hosts(self):
        self.assertEqual(employer_site({'employer':{'homepage':'http://company.example'}}),'https://company.example/')
        for value in ['https://user:secret@company.example','https://localhost','javascript:alert(1)','https://company.example/a b']:
            self.assertIsNone(employer_site({'employer':{'homepage':value}}),value)
        self.assertIsNone(employer_site({'employer':'invalid'}))

    def test_two_jobs_reuse_subunit_lookup_without_publishing_website_ownership(self):
        uids=[UID,UID[:-1]+'4'];child='998499526'
        class Fake(Fetcher):
            def __init__(self):super().__init__(Budget(2000,900));self.subunits=0
            def get(self,url,org,kind,**kwargs):
                if kind=='nav_token':body=b'eyJtest.test.test'
                elif kind=='nav_index':body=json.dumps({'items':[{'url':'/api/v1/feedentry/'+uid,
                    'date_modified':NOW.isoformat(),'_feed_entry':{'uuid':uid,'status':'ACTIVE','businessName':'Sample Company avd Oslo'}}
                    for uid in uids],'next_url':None}).encode()
                elif kind=='nav_subunit_identity':
                    self.subunits+=1;body=json.dumps({'organisasjonsnummer':child,'overordnetEnhet':ORG}).encode()
                else:
                    uid=url.rsplit('/',1)[-1];body=json.dumps({'uuid':uid,'status':'ACTIVE','ad_content':{
                        'uuid':uid,'title':'Synthetic engineering job','published':(NOW-dt.timedelta(days=1)).isoformat(),
                        'expires':(NOW+dt.timedelta(days=7)).isoformat(),
                        'employer':{'orgnr':child,'homepage':'https://company.example/'}}}).encode()
                return Response(url,200,body,NOW.isoformat())
        f=Fake();f.prefetched[ORG]=Response('https://data.brreg.no',200,b'{"navn":"Sample Company AS"}',NOW.isoformat())
        with patch.dict('os.environ',{'NAV_FEED_TOKEN':''}):prefetch_jobs(f,[ORG])
        self.assertEqual(len(f.prefetched_jobs[ORG]),2)
        self.assertEqual(f.subunits,1)
        self.assertEqual(f.nav_feed_report['requests'],5)
        self.assertEqual(len(f.prefetched_job_links),2)
        self.assertFalse(f.prefetched_site_candidates[ORG]['publication_evidence'])


if __name__=='__main__':unittest.main()
