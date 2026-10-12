"""Evidence-dated local cache of official BRREG bulk records, matched exactly.

No guessed freshness: each imported record must carry an explicit retrieval time
and an official registry source URL. The frozen eligible universe (numbers only)
is NOT sufficient to publish legal-identity claims.
"""
from __future__ import annotations
import datetime as dt
import gzip
import json
from pathlib import Path
from .core import Response, valid_org, normalized, digest

OFFICIAL = "https://data.brreg.no/enhetsregisteret/api/enheter/lastned"


def load_official_snapshot(path: Path, wanted: list[str], cache: dict[str, Response]) -> dict:
    targets = {x for x in wanted if valid_org(x) and x not in cache}
    count=0
    skipped=0
    open_file = gzip.open if path.suffix == '.gz' else open
    with open_file(path,'rt',encoding='utf-8') as fh:
        for line in fh:
            if not line.strip():
                continue
            item=json.loads(line)
            org=str(item.get('organisasjonsnummer','')) if isinstance(item,dict) else ''
            if org not in targets:
                continue
            fetched=item.get('_cache_retrieved_at')
            source=item.get('_cache_source_url')
            if not isinstance(fetched,str) or not isinstance(source,str) or source != OFFICIAL:
                skipped+=1
                continue
            try:
                stamp=dt.datetime.fromisoformat(fetched.replace('Z','+00:00'))
                if stamp.tzinfo is None or stamp > dt.datetime.now(dt.timezone.utc):
                    raise ValueError('Invalid cache timestamp')
            except ValueError:
                skipped+=1
                continue
            entity={k:v for k,v in item.items() if not k.startswith('_cache_')}
            if not isinstance(entity.get('navn'),str) or not entity['navn'].strip():
                skipped+=1
                continue
            if org in cache:
                skipped+=1
                continue
            raw=normalized(entity).encode()
            cache[org]=Response(OFFICIAL,200,raw,stamp.isoformat())
            count+=1
            targets.discard(org)
            if not targets:
                break
    return {"cache_path":str(path),"verified_records_loaded":count,
            "ineligible_or_unproven_skipped":skipped,"cache_unmatched":len(targets)}
