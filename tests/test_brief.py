"""Briefs must preserve source scope and cannot promote unsupported display data."""
import unittest
from fjordtrace.brief import build_brief


def fact(field, key, value, eid='e1', availability='available'):
    return dict(source_field=field, canonical_field=field+'.'+key, value=value,
                evidence_ids=[eid], availability=availability)


class BriefTests(unittest.TestCase):
    def record(self, *facts):
        return {'organization_number':'123456789', 'canonical_facts':list(facts),
                'legal_identity':{'name':'UNSUPPORTED NAME'}, 'jobs':[{'title':'UNSUPPORTED JOB'}]}

    def test_only_supported_facts_with_section_specific_citations(self):
        r=self.record(fact('legal_identity','name','Supported company','legal'),
                      fact('legal_identity','employees',0,'employees'),
                      fact('leadership','role:DAGL:x',{'name':'Person','role':'CEO','role_code':'DAGL'},'role'),
                      fact('jobs','job:bad',{'title':'Blocked job'},availability='blocked'))
        sections=build_brief(r)
        text=' '.join(s['text'] for s in sections)
        self.assertNotIn('UNSUPPORTED',text)
        self.assertNotIn('Blocked job',text)
        self.assertIn('Registered employee count: 0.',text)
        self.assertEqual(sections[0]['evidence_ids'],['legal','employees'])
        self.assertEqual(sections[1]['evidence_ids'],['role'])

    def test_accounts_preserve_period_currency_unit_and_do_not_mix_years(self):
        old={'amount':999,'period_end':'2024-12-31','currency':'NOK','unit':'as_reported'}
        new={'amount':12.75,'period_end':'2025-12-31','currency':'EUR','unit':'thousands'}
        sections=build_brief(self.record(fact('annual_accounts','financial:2024-12-31:revenue',old,'old'),
                                        fact('annual_accounts','financial:2025-12-31:revenue',new,'new')))
        self.assertEqual(sections[0]['evidence_ids'],['new'])
        self.assertIn('12.75 EUR (unit: thousands)',sections[0]['text'])
        self.assertIn('2025-12-31',sections[0]['text'])
        self.assertNotIn('999',sections[0]['text'])
        self.assertNotIn('growth',sections[0]['text'])

    def test_conflicting_amounts_abstain_and_missing_amount_is_not_zero(self):
        base={'amount':12,'period_end':'2025-12-31','currency':'NOK'}
        self.assertEqual(build_brief(self.record(
            fact('annual_accounts','financial:2025-12-31:revenue',base),
            fact('annual_accounts','financial:2025-12-31:revenue',{**base,'amount':13}))),[])
        self.assertEqual(build_brief(self.record(fact('annual_accounts','financial:2025-12-31:assets',
                                                    {**base,'amount':None}))),[])

    def test_malformed_leadership_and_unproven_website_are_not_synthesized(self):
        r=self.record(fact('leadership','role:bad','bad'),fact('website','candidate','https://unproven.example'))
        self.assertEqual(build_brief(r),[])


if __name__=='__main__':unittest.main()
