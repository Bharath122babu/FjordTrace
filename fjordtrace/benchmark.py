"""Hand-verified gold-corpus evaluation, strategy comparison and promotion gate.

Do not equate this with Builderr's hidden cumulative reference pool.
Gold JSONL format:
 {"organisation_number":"...", "verified_claims":[{"field":"jobs","key":"...","value":{...}}],
  "material_wrong_claims":[{"field":"...","key":"...","value":...}]}
Unknown claims remain UNJUDGED, not automatically classified false.
"""
from __future__ import annotations
import argparse
import json
from collections import defaultdict
from pathlib import Path
from .core import normalized, read_batch


def load_outputs(path: Path) -> dict[str, dict]:
    result={}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip(): continue
        row=json.loads(line)
        org=row.get('organisation_number') or row.get('organization_number')
        if org in result:
            raise ValueError('Duplicate company in evaluation results: '+str(org))
        result[org]=row
    return result


def sig(c):
    return (c.get('field'),c.get('key'),normalized(c.get('value')))


def score(gold_path: Path, output_path: Path) -> dict:
    outputs=load_outputs(output_path)
    per={}
    gold_count=0
    material_wrong=[]
    unjudged=0
    considered=set()
    for line in gold_path.read_text(encoding='utf-8').splitlines():
        if not line.strip():continue
        company=json.loads(line)
        org=company.get('organisation_number') or company.get('organisasjonsnummer')
        if org in considered:
            raise ValueError('Duplicate gold organisation number')
        considered.add(org)
        current=outputs.get(org,{})
        observed={sig(c) for c in current.get('claims',[])}
        expected={sig(c) for c in company.get('verified_claims',[])}
        forbidden={sig(c) for c in company.get('material_wrong_claims',[])}
        for target in (observed & forbidden):
            material_wrong.append({'organisation_number':org,'claim':target})
        unjudged+=len(observed-expected-forbidden)
        for fam in set(c[0] for c in expected):
            metrics=per.setdefault(fam, {'companies_with_verified_facts':0,'companies_recalled':0,'verified_facts':0,'facts_recalled':0})
            truths={c for c in expected if c[0]==fam}
            retrieved=truths&observed
            metrics['companies_with_verified_facts']+=1
            metrics['companies_recalled']+=bool(retrieved)
            metrics['verified_facts']+=len(truths)
            metrics['facts_recalled']+=len(retrieved)
            gold_count+=len(truths)
    for fam,m in per.items():
        company_recall=m['companies_recalled']/m['companies_with_verified_facts'] if m['companies_with_verified_facts'] else 0
        claim_recall=m['facts_recalled']/m['verified_facts'] if m['verified_facts'] else 0
        m['company_recall']=round(company_recall,4)
        m['claim_recall']=round(claim_recall,4)
        m['weighted_coverage']=round(.7*company_recall+.3*claim_recall,4)
    avg=sum(m['weighted_coverage'] for m in per.values())/len(per) if per else None
    return {'companies_in_gold':len(considered),'companies_in_output':len(outputs),
            'gold_claims':gold_count,'material_wrong_claims':material_wrong,
            'unjudged_published_claims':unjudged,
            'per_family':per,'macro_coverage_proxy':round(avg,4) if avg is not None else None,
            'scope':'hand-verified gold reference only; NOT official Builderr score'}


def compare(baseline: dict, challenger: dict, min_improvement:float=.01)->dict:
    a=baseline['macro_coverage_proxy'] or 0
    b=challenger['macro_coverage_proxy'] or 0
    failures=[]
    if challenger['material_wrong_claims']:
        failures.append('Challenger has material wrong-company or forbidden facts')
    if b-a<min_improvement:
        failures.append('Insufficient verified recall improvement')
    return {'promote':not failures,'baseline_proxy':a,'challenger_proxy':b,
            'coverage_delta':round(b-a,4),'reasons':failures,
            'warning':'Other prerequisites (evidence, cost, timing, rights) require separate checks'}


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument('--gold',required=True,type=Path)
    p.add_argument('--results',required=True,type=Path)
    p.add_argument('--baseline',type=Path)
    p.add_argument('--min-gain',type=float,default=.01)
    p.add_argument('--report',required=True,type=Path)
    a=p.parse_args(argv)
    challenger=score(a.gold,a.results)
    result={'challenger':challenger}
    if a.baseline:
        base=score(a.gold,a.baseline)
        result.update(baseline=base,promotion_gate=compare(base,challenger,a.min_gain))
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return 0

if __name__=='__main__':
    raise SystemExit(main())
