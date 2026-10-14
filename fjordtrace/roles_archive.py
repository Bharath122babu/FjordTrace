"""Stream the official public roles archive with bounded memory and provenance."""
from __future__ import annotations
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import urllib.request
import subprocess
import sys
from .core import REG, UA, NetworkError, Response, utcnow, valid_org

URL = REG + '/roller/totalbestand'
MAX_ARCHIVE_BYTES = 180_000_000


def array_items(stream, *, max_item_chars=1_000_000):
    """Decode a JSON array one item at a time; never load the population in RAM."""
    decoder = json.JSONDecoder()
    buffer, eof, opened, need_value, index = '', False, False, True, 0
    while True:
        buffer = buffer.lstrip()
        if not opened and buffer:
            if buffer[0] != '[': raise ValueError('Expected an official JSON array')
            buffer, opened = buffer[1:], True
            continue
        if opened and buffer:
            if need_value:
                if buffer[0] == ']':
                    if index and need_value == 'after_comma': raise ValueError('Trailing comma')
                    tail = buffer[1:] + stream.read(1024)
                    if tail.strip(): raise ValueError('Trailing archive data')
                    return
                try:
                    value, end = decoder.raw_decode(buffer)
                except json.JSONDecodeError:
                    if eof: raise ValueError('Truncated roles archive')
                else:
                    if end > max_item_chars or not isinstance(value, dict):
                        raise ValueError('Invalid or oversized role row')
                    yield index, value, buffer[:end].encode('utf-8')
                    index += 1
                    buffer, need_value = buffer[end:], False
                    continue
            else:
                if buffer[0] == ',':
                    buffer, need_value = buffer[1:], 'after_comma'
                    continue
                if buffer[0] == ']':
                    tail = buffer[1:] + stream.read(1024)
                    if tail.strip(): raise ValueError('Trailing archive data')
                    return
                raise ValueError('Missing array separator')
        if len(buffer) > max_item_chars + 131072:
            raise ValueError('Roles archive item exceeds memory cap')
        chunk = stream.read(131072)
        if not chunk:
            eof = True
            if not buffer.strip(): raise ValueError('Missing array terminator')
        else:
            buffer += chunk


def _acquire_direct(fetcher, directory: Path):
    """One counted official request, immutable compressed file, actual receipt."""
    if not fetcher.budget.claim(kind='roles_bulk'):
        raise NetworkError('blocked','Roles archive request budget unavailable')
    directory.mkdir(parents=True,exist_ok=True)
    receipt = {'organisation_number':'_roles_archive','kind':'roles_bulk','url':URL,
               'started_at':utcnow(),'state':'attempted','bytes':0}
    fetcher.request_log.append(receipt)
    fd, name = tempfile.mkstemp(prefix='roles-',suffix='.part',dir=directory)
    sha, count = hashlib.sha256(), 0
    try:
        req = urllib.request.Request(URL,headers={'User-Agent':os.environ.get('FJORDTRACE_USER_AGENT',UA),'Accept':'application/gzip','Accept-Encoding':'identity'})
        timeout = max(.1,min(30.0,fetcher.budget.remaining()-8))
        with os.fdopen(fd,'wb') as output, fetcher.opener.open(req,timeout=timeout) as response:
            if response.url != URL: raise ValueError('Unexpected roles archive origin')
            length = response.headers.get('Content-Length')
            if length and int(length) > MAX_ARCHIVE_BYTES: raise ValueError('Roles archive exceeds cap')
            while True:
                if fetcher.budget.remaining() <= 10: raise TimeoutError('Roles archive deadline')
                chunk = response.read1(524288)
                if not chunk: break
                count += len(chunk)
                if count > MAX_ARCHIVE_BYTES: raise ValueError('Roles archive exceeds cap')
                output.write(chunk);sha.update(chunk)
            output.flush();os.fsync(output.fileno())
            metadata={'source_archive_url':URL,'source_archive_sha256':sha.hexdigest(),
                'source_archive_bytes':count,'retrieved_at':utcnow(),
                'source_last_modified_header':response.headers.get('Last-Modified'),
                'http_status':response.status,'archive_format':'gzip_json_array'}
        final = directory/(sha.hexdigest()+'.json.gz')
        if final.exists():
            with final.open('rb') as existing:
                if hashlib.file_digest(existing,'sha256').hexdigest()!=sha.hexdigest():
                    raise ValueError('Existing immutable archive was altered')
            Path(name).unlink()
        else:
            os.replace(name,final)
        receipt.update(state='available',bytes=count,completed_at=utcnow(),status=metadata['http_status'])
        return final,metadata
    except Exception as exc:
        receipt.update(state='failed',bytes=count,error=type(exc).__name__,completed_at=utcnow())
        raise
    finally:
        Path(name).unlink(missing_ok=True)


def acquire(fetcher, directory: Path):
    """Bound archive acquisition independently of DNS, headers and slow streams.

    The archive gets at most one quarter of the remaining deadline, capped at
    ten minutes. A stopped download falls back to individual exact-company
    role lookups without consuming the entire batch deadline.
    """
    if fetcher.budget.remaining() < 12 or not fetcher.budget.claim(kind='roles_bulk'):
        raise NetworkError('blocked','Roles archive budget unavailable')
    directory = directory.resolve()
    directory.mkdir(parents=True,exist_ok=True)
    limit = min(600.0, max(.1,fetcher.budget.remaining()*.25))
    receipt={'organisation_number':'_roles_archive','kind':'roles_bulk','url':URL,
             'started_at':utcnow(),'state':'attempted','bytes':0}
    fetcher.request_log.append(receipt)
    try:
        with tempfile.TemporaryDirectory(prefix='roles-worker-',dir=directory) as temp:
            staging=Path(temp).resolve()
            if not staging.is_relative_to(directory):raise ValueError('Unsafe archive staging path')
            flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
            process=subprocess.run([sys.executable,'-m','fjordtrace.roles_archive','--acquire',str(staging),
                                    '--seconds',str(limit)],capture_output=True,text=True,
                                   timeout=limit,creationflags=flags)
            if process.returncode:raise NetworkError('failed','Roles archive acquisition worker failed')
            result=json.loads(process.stdout)
            metadata=result['metadata']
            import re
            sha=metadata['source_archive_sha256']
            if not re.fullmatch('[a-f0-9]{64}',sha):raise ValueError('Invalid archive hash')
            source=staging/(sha+'.json.gz');final=directory/source.name
            with source.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=sha:raise ValueError('Worker archive hash differs')
            if final.exists():
                with final.open('rb') as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=sha:raise ValueError('Existing archive was altered')
            else:os.replace(source,final)
            receipt.update(state='available',bytes=metadata['source_archive_bytes'],status=metadata['http_status'],completed_at=utcnow())
            return final,metadata
    except Exception as exc:
        receipt.update(state='failed',error=type(exc).__name__,completed_at=utcnow())
        if isinstance(exc,subprocess.TimeoutExpired):
            raise NetworkError('failed','Roles archive worker deadline exceeded') from None
        raise


def prefetch_roles(fetcher, orgs: list[str], directory: Path):
    requested={o for o in orgs if valid_org(o)}
    report={'source_url':URL,'requested':len(requested),'matched':0,'complete_scan':False}
    fetcher.roles_archive_report=report
    started=time.monotonic()
    try:
        path,metadata=acquire(fetcher,directory)
        report.update(metadata,local_archive_path=str(path))
        observed=set()
        with gzip.open(path,'rt',encoding='utf-8') as stream:
            for index,row,raw in array_items(stream):
                if fetcher.budget.remaining() <= 10: raise TimeoutError('Roles scan deadline')
                org=str(row.get('organisasjonsnummer',''))
                if org not in requested: continue
                if org in observed: raise ValueError('Duplicate exact organisation in roles archive')
                observed.add(org)
                response=Response(URL,200,raw,metadata['retrieved_at'])
                response.archive_metadata={**metadata,'archive_row_index':index}
                fetcher.prefetched_roles[org]=response
        report.update(matched=len(observed),complete_scan=True)
    except (OSError, ValueError, NetworkError, EOFError) as exc:
        # A partial source is not a complete observation of missing roles.
        report.update(error_class=type(exc).__name__,matched=len(fetcher.prefetched_roles))
    report['elapsed_seconds']=round(time.monotonic()-started,3)


def audit_archive_rows(records: list[dict], db_file: Path):
    """Validate projected bytes against the retained original compressed source."""
    import re
    groups,errors,verified={},[],0
    for record in records:
        for ev in record.get('source_snapshots',[]):
            if ev.get('extraction_method')!='official_roles_archive_row_v1':continue
            sha=ev.get('source_archive_sha256','')
            index=ev.get('archive_row_index')
            if (not re.fullmatch('[a-f0-9]{64}',sha) or not isinstance(index,int) or index<0
                or ev.get('source_archive_url')!=URL or ev.get('url')!=URL):
                errors.append('Invalid roles archive provenance metadata');continue
            groups.setdefault(sha,{}).setdefault(index,[]).append((record['organization_number'],ev['content_sha256']))
    for sha,wanted in groups.items():
        path=db_file.parent/'source-archives'/(sha+'.json.gz')
        try:
            with path.open('rb') as stream:
                if hashlib.file_digest(stream,'sha256').hexdigest()!=sha:
                    raise ValueError('Immutable compressed roles archive hash differs')
            found=set()
            with gzip.open(path,'rt',encoding='utf-8') as stream:
                for index,row,raw in array_items(stream):
                    if index not in wanted:continue
                    found.add(index)
                    for org,body_hash in wanted[index]:
                        if str(row.get('organisasjonsnummer'))!=org or hashlib.sha256(raw).hexdigest()!=body_hash:
                            errors.append('Roles source row differs from exact retained archive')
                        else:verified+=1
            if found!=wanted.keys():errors.append('Roles source row index is absent from retained archive')
        except (OSError,ValueError,EOFError) as exc:
            errors.append('Roles archive verification failed: '+type(exc).__name__)
    return errors,verified


if __name__=='__main__':
    import argparse
    from .core import Budget, Fetcher
    parser=argparse.ArgumentParser()
    parser.add_argument('--acquire',type=Path,required=True)
    parser.add_argument('--seconds',type=float,required=True)
    args=parser.parse_args()
    try:
        _,metadata=_acquire_direct(Fetcher(Budget(1,args.seconds+10)),args.acquire)
        print(json.dumps({'metadata':metadata}))
    except Exception as exc:
        print(json.dumps({'error_class':type(exc).__name__}))
        raise SystemExit(1)
