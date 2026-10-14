"""Compare observed source coverage, without calling it recall or an official score."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    rows = [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if len({r['organization_number'] for r in rows}) != len(rows):
        raise ValueError('Coverage comparison requires unique company inputs')
    return {r['organization_number']:r for r in rows}


def measures(rows):
    return {
        'companies':len(rows),
        'financial_profiles':sum(bool(r['annual_accounts']['figures']) for r in rows.values()),
        'leadership_profiles':sum(bool(r['leadership']) for r in rows.values()),
        'verified_websites':sum(r['website_identity']=='exact_org_number_visible' for r in rows.values()),
        'job_profiles':sum(bool(r['jobs']) for r in rows.values()),
        'jobs':sum(len(r['jobs']) for r in rows.values()),
        'activity_profiles':sum(bool(r['public_activity']) for r in rows.values()),
        'activities':sum(len(r['public_activity']) for r in rows.values()),
        'financial_claims':sum(c['field']=='annual_accounts' and c['key'].startswith('financial:') for r in rows.values() for c in r['claims']),
        'total_claims':sum(len(r['claims']) for r in rows.values()),
        'failed_profiles':sum(r['status']=='failed' for r in rows.values()),
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--challenger',type=Path,required=True)
    p.add_argument('--report',type=Path,required=True)
    args=p.parse_args()
    old,new=read(args.baseline),read(args.challenger)
    if old.keys()!=new.keys():
        raise ValueError('Compare the same company set; do not pool unmatched samples')
    a,b=measures(old),measures(new)
    report={'baseline':a,'challenger':b,'delta':{k:b[k]-a[k] for k in a},
            'input_artifact_sha256':{str(path):hashlib.file_digest(path.open('rb'),'sha256').hexdigest() for path in [args.baseline,args.challenger]},
            'qualification_score':None,'precision':None,'recall':None,
            'promotion':'NOT CERTIFIED: requires independent semantic review and official reference pool',
            'scope':'Observed extraction coverage on the same input set. Live times differ; not a frozen-source accuracy experiment.'}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
