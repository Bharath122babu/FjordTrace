"""Inspect retained first-party markup without network calls or source execution."""
import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fjordtrace.core import SiteParser


def main():
    p=argparse.ArgumentParser();p.add_argument('--profiles',type=Path,required=True)
    p.add_argument('--db',type=Path,required=True);p.add_argument('--report',type=Path,required=True)
    a=p.parse_args();rows=[json.loads(l) for l in a.profiles.read_text(encoding='utf-8').splitlines() if l.strip()]
    db=sqlite3.connect(f'file:{a.db.resolve()}?mode=ro',uri=True)
    snapshots={e['snapshot_id']:e for r in rows if r.get('website_identity')=='exact_org_number_visible'
               for e in r['source_snapshots'] if e['source_type']=='company_website'}
    types,publishers=Counter(),Counter()
    for sid,e in snapshots.items():
        body=db.execute('SELECT content FROM snapshots WHERE id=?',(sid,)).fetchone()[0]
        if hashlib.sha256(body).hexdigest()!=e['content_sha256']:raise ValueError('Changed snapshot')
        parser=SiteParser();parser.feed(body.decode('utf-8','replace'))
        for obj in parser.jsonld():
            value=obj.get('@type',[]);kinds=value if isinstance(value,list) else [value]
            types.update(k for k in kinds if isinstance(k,str))
            publisher=obj.get('publisher')
            if isinstance(publisher,dict):publishers.update([','.join(sorted(publisher))])
    db.close()
    result={'retained_verified_site_pages':len(snapshots),'jsonld_types':dict(types),
            'publisher_object_keys':dict(publishers),'network_requests':0,
            'limitation':'Markup availability, not verified publication recall or an official score.'}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
