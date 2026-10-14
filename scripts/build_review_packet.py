"""Prepare source-linked cases for a human; never auto-certify factual correctness."""
import argparse
import hashlib
import html
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser();p.add_argument('--profiles',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    rows=[json.loads(l) for l in a.profiles.read_text(encoding='utf-8').splitlines() if l.strip()]
    selected=[];used=set();limits={'jobs':2,'website':5,'annual_accounts':5,'leadership':4,'workplaces':4,'legal_identity':3}
    for field,limit in limits.items():
        for r in rows:
            if (field,r['organization_number']) in used:continue
            claims=[c for c in r['claims'] if c['field']==field]
            if field=='website':claims=[c for c in claims if c['key']=='verified_site_identity']
            if field=='annual_accounts':claims=[c for c in claims if c['key'].startswith('financial:') and c['key'].endswith(':revenue')]
            if field=='leadership':claims=[c for c in claims if c['value'].get('role_code') in ('DAGL','LEDE')]
            if field=='workplaces':claims=[c for c in claims if c['key'].startswith('subunit:')]
            if field=='legal_identity':claims=[c for c in claims if c['key']=='name']
            if not claims:continue
            c=claims[0];snaps={s['snapshot_id']:s for s in r['source_snapshots']}
            sources=[{'url':c['source_url'],'retrieved_at':c['retrieved_at'],'sha256':c['content_sha256']}]
            for sid in c.get('identity_evidence_ids',[]):
                ev=snaps[sid]
                if ev['url']!=c['source_url']:sources.append({'url':ev['url'],'retrieved_at':ev['retrieved_at'],'sha256':ev['content_sha256']})
            selected.append({'case_id':'review-'+str(len(selected)+1).zfill(3),'organization_number':r['organization_number'],
                'legal_name':r['legal_identity']['name'],'field':field,'claim_key':c['key'],
                'parser_expected_value':c['value'],'reporting_period':c.get('reporting_period'),
                'source_path':c.get('source_locator',{}).get('path'),'sources':sources,'review_status':'UNREVIEWED',
                'reviewer':None,'correct_company':None,'supported_value':None,'notes':None})
            used.add((field,r['organization_number']));limit-=1
            if not limit:break
    a.output.mkdir(parents=True,exist_ok=True)
    (a.output/'cases.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in selected),encoding='utf-8')
    esc=lambda s:html.escape(str(s),quote=True)
    sections=[]
    for c in selected:
        links=''.join(f'<li><a href="{esc(s["url"])}" target="_blank" rel="noopener">Source</a> · retrieved {esc(s["retrieved_at"])} · SHA256 {esc(s["sha256"])}</li>' for s in c['sources'])
        value=c['parser_expected_value'];public=value.get('url') if c['field']=='jobs' else None
        posting=f'<p><a href="{esc(public)}" target="_blank" rel="noopener">Public job posting</a></p>' if public else ''
        sections.append(f'<article><h2>{esc(c["case_id"])} · {esc(c["legal_name"])} · {esc(c["organization_number"])}</h2><p>{esc(c["field"])} / {esc(c["claim_key"])}</p><pre>{esc(json.dumps(value,ensure_ascii=False,indent=2))}</pre><p>Period: {esc(c["reporting_period"])} · JSON path: {esc(c["source_path"])}</p><ul>{links}</ul>{posting}<p><b>UNREVIEWED.</b> Check the correct legal company, exact value, period, currency/unit and any employer-parent relationship against original sources. Record your name, case ID, verdict and discrepancies.</p></article>')
    text='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FjordTrace independent review packet</title><style>body{font:16px system-ui;max-width:1000px;margin:30px auto;padding:16px}article{border-top:1px solid #ccc;padding:20px 0}pre,li{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Independent review pending</h1><p>These are parser-produced expectations, not human ground truth. Automated integrity checks do not certify factual precision. Source bodies remain in the local evidence database; protected NAV APIs may require authorised access. The sample is deliberately selected for review, not a random precision estimate.</p>'+''.join(sections)+'</html>'
    (a.output/'review.html').write_text(text,encoding='utf-8')
    report={'cases':len(selected),'reviewed_cases':0,'source_profiles_sha256':hashlib.sha256(a.profiles.read_bytes()).hexdigest(),
            'status':'Independent human review pending','precision':None,'official_score':None}
    (a.output/'manifest.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,indent=2))


if __name__=='__main__':main()
