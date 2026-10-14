"""Comparisons must preserve amounts/periods and keep injected markup inert."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from fjordtrace.viewer import comparison_record, generate, url_link


def claim(field,key,value):
    return {'field':field,'key':key,'value':value,'source_url':'https://source.example/record',
            'retrieved_at':'2026-10-15T00:00:00+00:00','content_sha256':'a'*64}


class ComparisonTests(unittest.TestCase):
    def test_pagination_retains_every_profile_and_claim_in_inert_templates(self):
        rows=[{'organization_number':str(900000000+i),'legal_identity':{'name':'Company '+str(i)},
               'claims':[claim('legal_identity','name','Company '+str(i))]} for i in range(41)]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'input').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
            generate(p/'input',p/'viewer');text=(p/'viewer').read_text(encoding='utf-8')
            self.assertEqual(text.count('<template data-search='),41)
            payload=re.search(r'<script id="comparison-data" type="application/json">(.*?)</script>',text,re.S).group(1)
            self.assertEqual([r['org'] for r in json.loads(payload)],[r['organization_number'] for r in rows])
            self.assertIn('Company 40',text)
            self.assertIn('id="next-page"',text)

    def test_job_public_link_keeps_api_and_employer_identity_sources(self):
        c=claim('jobs','nav:job',{'title':'Supported vacancy','posted':'2026-10-14','url':'https://arbeidsplassen.nav.no/stillinger/stilling/example'})
        c['source_url']='https://pam-stilling-feed.nav.no/api/v1/feedentry/example'
        c['identity_evidence_ids']=['parent']
        r={'claims':[c],'source_snapshots':[{'snapshot_id':'parent','url':'https://data.brreg.no/enhetsregisteret/api/underenheter/998499526',
            'retrieved_at':'2026-10-15T00:00:00+00:00','content_sha256':'b'*64}]}
        item=comparison_record(r)['cells']['Supported job records'][0]
        self.assertEqual(item['public_url'],c['value']['url'])
        self.assertEqual([s['label'] for s in item['sources']],['Source','Identity source'])
        self.assertEqual(item['sources'][0]['url'],c['source_url'])

    def test_latest_amount_preserves_currency_unit_and_zero_employee_count(self):
        c={'organization_number':'123456789','claims':[
            claim('legal_identity','employees',0),
            claim('annual_accounts','financial:2024-12-31:revenue',{'amount':900,'period_end':'2024-12-31','currency':'NOK'}),
            claim('annual_accounts','financial:2025-12-31:revenue',{'amount':12.75,'period_end':'2025-12-31','currency':'EUR','unit':'thousands'})]}
        cells=comparison_record(c)['cells']
        self.assertEqual(cells['Registered employees'][0]['text'],'0')
        self.assertEqual(cells['Revenue'][0]['text'],'12.75 EUR (unit: thousands); period ending 2025-12-31')
        self.assertEqual(cells['Revenue'][0]['sources'][0]['url'],'https://source.example/record')

    def test_unknown_and_conflicting_amounts_do_not_become_zero_or_a_guess(self):
        c={'claims':[claim('annual_accounts','latest_filing_year',2025)],'annual_accounts':{'revenue':888}}
        self.assertNotIn('Revenue',comparison_record(c)['cells'])
        value={'amount':1,'period_end':'2025-12-31','currency':'NOK'}
        c['claims']=[claim('annual_accounts','financial:2025-12-31:revenue',value),
                     claim('annual_accounts','financial:2025-12-31:revenue',{**value,'amount':2})]
        self.assertNotIn('Revenue',comparison_record(c)['cells'])

    def test_script_closing_markup_is_inert_in_html_and_embedded_comparison_data(self):
        title='</script><script>alert(1)</script>'
        c={'organization_number':'123456789','legal_identity':{'name':title},'claims':[claim('legal_identity','name',title)]}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'in').write_text(json.dumps(c)+'\n',encoding='utf-8')
            generate(p/'in',p/'out.html');html=(p/'out.html').read_text(encoding='utf-8')
            self.assertNotIn('<script>alert(1)</script>',html)
            data=re.search(r'<script id="comparison-data" type="application/json">(.*?)</script>',html,re.S).group(1)
            self.assertEqual(json.loads(data)[0]['name'],title)
        self.assertNotIn('<a ',url_link('https://user:secret@source.example/'))
