import json
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from intake import CATALOG, collect, index_census, read_cached, cache_for, MAX_DOCUMENTS
import runtime


class Intake(unittest.TestCase):
    def test_restored_catalog_preserves_snapshot_without_network(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'census-catalog.json'
            snapshot = dict(catalog_sha256='a' * 64, retrieved_at='2026-12-22T09:00:00Z',
                            catalog_entries=2, commercial_entries=1,
                            datasets=[dict(source=CATALOG, status='catalog_metadata_only')])
            path.write_text(json.dumps(snapshot))
            with patch('intake.urlopen', side_effect=AssertionError('unexpected catalog request')):
                receipt = index_census(root)
            self.assertIs(receipt['cache_hit'], True)
            self.assertEqual(receipt['retrieved_at'], snapshot['retrieved_at'])
            self.assertEqual(json.loads(path.read_text()), snapshot)

    def test_bound_dedupe_failure_isolation_and_reuse(self):
        rows=[{'url':f'https://example.org/{i}'} for i in range(30)]
        rows.insert(0,rows[0]); rows.insert(0,{'url':'http://bad.example/'})
        with tempfile.TemporaryDirectory() as root:
            def fetch(url):
                if url.endswith('/1'):raise OSError('unavailable')
                return 'actual source text '+url
            receipt=collect(rows,root,fetch)
            self.assertEqual(receipt['documents_requested'],MAX_DOCUMENTS)
            self.assertEqual(receipt['documents_staged'],19)
            self.assertEqual(receipt['verified_claims_added'],0)
            self.assertFalse(receipt['brain_delivery_verified'])
            url=rows[2]['url']
            with patch.dict(os.environ,{'GB2_SOURCE_CACHE':root}), patch.object(runtime,'retrieve_live',side_effect=AssertionError('redundant fetch')):
                self.assertEqual(runtime.retrieve(url),fetch(url))
            saved=cache_for(root,url)
            doc=json.loads(saved.read_text());doc['text']='tampered';saved.write_text(json.dumps(doc))
            self.assertIsNone(read_cached(root,url))
            with patch.dict(os.environ,{'GB2_SOURCE_CACHE':root}), patch.object(runtime,'retrieve_live',return_value='fresh'):
                self.assertEqual(runtime.retrieve(url),'fresh')

    def test_unseen_priority(self):
        with tempfile.TemporaryDirectory() as root:
            rows=[{'url':f'https://example.org/{i}'} for i in range(21)]
            result=collect(rows,root,lambda u:u,[rows[0]['url']])
            self.assertEqual(result['documents_staged'],20)
            self.assertNotIn(rows[0]['url'],[r['url'] for r in result['sources']])
