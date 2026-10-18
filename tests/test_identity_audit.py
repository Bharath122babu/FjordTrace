"""Catch altered canonical facts even when the source locator remains intact."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from fjordtrace.audit import run_audit
from fjordtrace.core import Budget, Fetcher, Response, read_batch, run_batch

ROOT = Path(__file__).resolve().parents[1]
ORG = read_batch(ROOT / 'examples/synthetic-100.jsonl')[0]


class IdentityAuditTests(unittest.TestCase):
    def build(self, folder, *, purpose_only=False):
        class Registry(Fetcher):
            def get(self, url, org, kind):
                response = super().get(url, org, kind)
                if kind == 'entity' and purpose_only:
                    body = json.loads(response.body)
                    body.pop('aktivitet', None)
                    body['vedtektsfestetFormaal'] = ['Purpose from the actual source']
                    return Response(response.url, 200, json.dumps(body).encode(), response.retrieved_at)
                return response
        inp, output, db = folder / 'input', folder / 'output', folder / 'db'
        inp.write_text(ORG + '\n', encoding='utf-8')
        run_batch([ORG], Registry(Budget(20, 30), fixtures=ROOT / 'fixtures'), db, output,
                  fetch_roles=False)
        return inp, output, db

    def test_purpose_fallback_has_resolvable_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp, output, db = self.build(Path(tmp), purpose_only=True)
            record = json.loads(output.read_text(encoding='utf-8'))
            claim = next(c for c in record['claims'] if c['key'] == 'activity')
            self.assertEqual(claim['selector'], '$.vedtektsfestetFormaal')
            self.assertEqual(claim['value'], ['Purpose from the actual source'])
            self.assertTrue(run_audit(inp, output, db)['valid'])

    def test_modified_claim_projection_and_wrong_field_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            inp, output, db = self.build(Path(tmp))
            original = json.loads(output.read_text(encoding='utf-8'))
            self.assertTrue(run_audit(inp, output, db)['valid'])
            for mutation in ('claim', 'projection', 'wrong_field'):
                with self.subTest(mutation=mutation):
                    row = copy.deepcopy(original)
                    claim = next(c for c in row['claims'] if c['field'] == 'legal_identity' and c['key'] == 'name')
                    if mutation == 'claim':
                        claim['value'] = 'Unrelated company AS'
                    elif mutation == 'projection':
                        row['legal_identity']['name'] = 'Unrelated company AS'
                    else:
                        claim['key'] = 'industry'
                    output.write_text(json.dumps(row) + '\n', encoding='utf-8')
                    audit = run_audit(inp, output, db)
                    self.assertFalse(audit['valid'])
                    self.assertTrue(any('legal identity' in e for e in audit['audit_errors']))
