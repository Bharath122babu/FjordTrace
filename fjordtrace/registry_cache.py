"""Evidence-dated local cache of official BRREG bulk records, matched exactly.

No guessed freshness: each imported record must carry an explicit retrieval time
and an official registry source URL. The frozen eligible universe (numbers only)
is NOT sufficient to publish legal-identity claims.
"""
from __future__ import annotations
import datetime as dt
import gzip
import json
import csv
import hashlib
from pathlib import Path
from .core import Response, valid_org, normalized, digest

OFFICIAL = "https://data.brreg.no/enhetsregisteret/api/enheter/lastned"


def load_official_snapshot(path: Path, wanted: list[str], cache: dict[str, Response]) -> dict:
    if ".csv" in path.suffixes:
        return load_csv_snapshot(path, wanted, cache)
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


def load_csv_snapshot(path: Path, wanted: list[str], cache: dict[str, Response]) -> dict:
    """Evaluator-owned CSV with acquisition metadata; never invent its freshness."""
    metadata_path = Path(str(path) + ".metadata.json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("source_url") != OFFICIAL + "/csv":
        raise ValueError("CSV acquisition must name the official bulk source")
    stamp = dt.datetime.fromisoformat(metadata["retrieved_at"].replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp > dt.datetime.now(dt.timezone.utc):
        raise ValueError("Invalid snapshot acquisition timestamp")
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    if hasher.hexdigest() != metadata.get("sha256"):
        raise ValueError("Frozen CSV checksum mismatch")
    targets = {o for o in wanted if valid_org(o) and o not in cache}
    loaded = 0
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(8192)
        stream.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
        for row in csv.DictReader(stream, dialect=dialect):
            org = row.get("organisasjonsnummer", "")
            if org not in targets or not row.get("navn"):
                continue
            entity = {}
            for key, value in row.items():
                if not key or value in (None, ""):
                    continue
                cursor = entity
                parts = key.split(".")
                for part in parts[:-1]:
                    cursor = cursor.setdefault(part, {})
                if key == "antallAnsatte":
                    try:
                        value = int(value)
                    except ValueError:
                        continue
                elif value.lower() in ("true", "false"):
                    value = value.lower() == "true"
                cursor[parts[-1]] = value
            if isinstance(entity.get("forretningsadresse", {}).get("adresse"), str):
                entity["forretningsadresse"]["adresse"] = [entity["forretningsadresse"]["adresse"]]
            # A CSV row is a projection, with the raw row and original archive
            # checksum retained inside its snapshot for reproducibility.
            entity["_bulk_provenance"] = {**metadata, "raw_csv_row": row}
            cache[org] = Response(OFFICIAL + "/csv", 200, normalized(entity).encode(), stamp.isoformat())
            loaded += 1
            targets.remove(org)
            if not targets:
                break
    return {"cache_path": str(path), "snapshot_sha256": hasher.hexdigest(),
            "verified_records_loaded": loaded, "cache_unmatched": len(targets)}
