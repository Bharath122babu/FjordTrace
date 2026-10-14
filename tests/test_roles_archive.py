"""Streaming bulk extraction must preserve exact rows and reject broken inputs."""
import gzip
import io
import json
import tempfile
import hashlib
import unittest
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch
from fjordtrace.roles_archive import array_items, prefetch_roles, URL, audit_archive_rows
from fjordtrace.core import Fetcher, Budget, read_batch

ROOT=Path(__file__).resolve().parents[1]
ORG=read_batch(ROOT/'examples/synthetic-100.jsonl')[0]


class ArchiveTests(unittest.TestCase):
    def test_hung_acquisition_process_is_killed_before_batch_deadline(self):
        original_run=subprocess.run
        def hang(command,**kwargs):
            return original_run([sys.executable,'-c','import time;time.sleep(60)'],**kwargs)
        with tempfile.TemporaryDirectory() as tmp:
            f=Fetcher(Budget(10,12.5))
            started=time.monotonic()
            with patch('fjordtrace.roles_archive.subprocess.run',side_effect=hang):
                prefetch_roles(f,[ORG],Path(tmp))
            self.assertLess(time.monotonic()-started,8)
            self.assertGreater(f.budget.remaining(),5)
            self.assertFalse(f.roles_archive_report['complete_scan'])
            self.assertEqual(f.roles_archive_report['error_class'],'NetworkError')
            self.assertEqual(list(Path(tmp).iterdir()),[])
    def test_archive_hash_row_identity_and_body_are_independently_verified(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'source-archives';folder.mkdir()
            row={'organisasjonsnummer':ORG,'rollegrupper':[]}
            raw=json.dumps(row).encode()
            compressed=gzip.compress(b'['+raw+b']')
            sha=hashlib.sha256(compressed).hexdigest()
            path=folder/(sha+'.json.gz');path.write_bytes(compressed)
            ev={'extraction_method':'official_roles_archive_row_v1','source_archive_sha256':sha,
                'archive_row_index':0,'source_archive_url':URL,'url':URL,'content_sha256':hashlib.sha256(raw).hexdigest()}
            records=[{'organization_number':ORG,'source_snapshots':[ev]}]
            self.assertEqual(audit_archive_rows(records,root/'db'),([],1))
            ev['archive_row_index']=1
            self.assertTrue(audit_archive_rows(records,root/'db')[0])
            ev['archive_row_index']=0;path.write_bytes(b'tampered')
            self.assertTrue(audit_archive_rows(records,root/'db')[0])
    def test_chunk_boundaries_unicode_and_immutable_row_bytes(self):
        class SmallChunks(io.StringIO):
            def read(self,n=-1):return super().read(min(n,7))
        text='[ {"organisasjonsnummer":"'+ORG+'","navn":"Ørjan"}, {"n":2} ]'
        items=list(array_items(SmallChunks(text)))
        self.assertEqual(len(items),2)
        self.assertEqual(items[0][1]['navn'],'Ørjan')
        self.assertEqual(json.loads(items[0][2]),items[0][1])

    def test_truncation_separator_scalar_and_oversize_are_rejected(self):
        for text in ['[{"x":1}', '[{"x":1},]', '[{} {}]', '[1]', '{}']:
            self.assertRaises(ValueError,list,array_items(io.StringIO(text)))
        self.assertRaises(ValueError,list,array_items(io.StringIO('[{"x":"'+('a'*60)+'"}]'),max_item_chars=30))

    def test_only_requested_company_is_prefetched_with_real_archive_locator(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'roles.gz'
            body=[{'organisasjonsnummer':ORG,'rollegrupper':[]},
                  {'organisasjonsnummer':'999999999','rollegrupper':[]}]
            with gzip.open(p,'wt',encoding='utf-8') as f:json.dump(body,f)
            f=Fetcher(Budget(10,30))
            with patch('fjordtrace.roles_archive.acquire',return_value=(p,{'source_archive_sha256':'fixture-only','retrieved_at':'2026-10-13T00:00:00+00:00'})):
                prefetch_roles(f,[ORG],Path(tmp))
            self.assertEqual(set(f.prefetched_roles),{ORG})
            self.assertEqual(f.prefetched_roles[ORG].archive_metadata['archive_row_index'],0)
            self.assertEqual(f.get(URL,ORG,'roles').url,URL)
            self.assertTrue(f.roles_archive_report['complete_scan'])


if __name__=='__main__':unittest.main()
