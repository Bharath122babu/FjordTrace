"""Extend a local sample from the checksum-pinned public universe, then shuffle.

This is a workload sample, never Builderr's private evaluation company set.
"""
import argparse
import gzip
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fjordtrace.core import read_batch, org_from, valid_org

EXPECTED='b82d6a3e7231d1759a958c282bc4366b80ec2fab8095053d8ed7fa9cd01bc838'


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--existing',type=Path,action='append',required=True)
    p.add_argument('--size',type=int,required=True)
    p.add_argument('--seed',type=int,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--universe',type=Path,default=ROOT/'evaluation/reference/universe.jsonl.gz')
    a=p.parse_args()
    raw=gzip.decompress(a.universe.read_bytes())
    if hashlib.sha256(raw).hexdigest()!=EXPECTED:raise ValueError('Public universe checksum mismatch')
    universe=[org_from(json.loads(line)) for line in raw.decode('utf-8').splitlines() if line.strip()]
    selected=[org for path in a.existing for org in read_batch(path)]
    if len(selected)!=len(set(selected)) or not set(selected)<=set(universe):raise ValueError('Existing sample is duplicated or outside universe')
    if not len(selected)<=a.size<=len(universe):raise ValueError('Invalid sample size')
    taken=set(selected);remaining=[org for org in universe if org not in taken]
    rng=random.Random(a.seed);added=rng.sample(remaining,a.size-len(selected))
    selected+=added;rng.shuffle(selected)
    if not all(valid_org(org) for org in selected):raise ValueError('Invalid company identifier')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    data=''.join(json.dumps({'organisation_number':org})+'\n' for org in selected)
    a.output.write_text(data,encoding='utf-8')
    report={'size':len(selected),'added_unseen_companies':len(added),'added_orgs':added,'seed':a.seed,
        'method':'Uniform additional sample excluding existing companies; deterministic full shuffle prevents placing held-out additions last under quotas.',
        'universe_sha256':EXPECTED,'input_sha256':hashlib.sha256(a.output.read_bytes()).hexdigest(),
        'scope':'Local workload; not the official private collection or an independent gold set.'}
    a.output.with_suffix('.sampling.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='added_orgs'},indent=2))


if __name__=='__main__':main()
