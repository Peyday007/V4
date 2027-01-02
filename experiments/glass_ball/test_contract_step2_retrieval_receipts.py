import json
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path

import step2_public_prepare as step
import research_preflight as preflight
from market_sources import Sources


class Step2Retrieval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        state = json.loads(Path('public-research-state.json').read_bytes())
        cls.queries = preflight.prepare_plan(state)['queries'][:step.WIDTH]
        cls.failed_search, cls.failed_read, cls.empty, cls.readable = cls.queries[:4]

        class Source:
            def search(self, query):
                if query == cls.failed_search:
                    raise OSError('controlled private error')
                if query == cls.empty:
                    return []
                suffix = 'bad' if query == cls.failed_read else 'good'
                return [dict(kind='web', url='https://example.org/' + suffix,
                             title=query['phrase'], snippet=query['phrase'])]

            def read(self, item, parse):
                if item['url'].endswith('/bad'):
                    raise OSError('controlled private error')
                return 'Controlled content remains unverified. ' * 24

        cls.source = Source()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'receipt.json'
            step.prepare('.', path, cls.source)
            cls.raw = path.read_text()
            cls.receipt = json.loads(cls.raw)

    def test_search_failure_remains_unknown_after_reload(self):
        row = self.receipt.get('query_outcomes', {}).get(preflight.fingerprint(self.failed_search))
        self.assertEqual(row, 'RETRIEVAL_FAILED_UNKNOWN')

    def test_read_failure_remains_unknown_after_reload(self):
        row = self.receipt.get('query_outcomes', {}).get(preflight.fingerprint(self.failed_read))
        self.assertEqual(row, 'RETRIEVAL_FAILED_UNKNOWN')

    def test_empty_search_is_separate_from_transport_failure(self):
        row = self.receipt.get('query_outcomes', {}).get(preflight.fingerprint(self.empty))
        self.assertEqual(row, 'NO_READABLE_SOURCE_UNKNOWN')

    def test_readable_outcome_remains_unverified_after_reload(self):
        row = self.receipt.get('query_outcomes', {}).get(preflight.fingerprint(self.readable))
        self.assertEqual(row, 'READABLE_UNVERIFIED')
        self.assertEqual(set(self.receipt['query_outcomes']),
                         {preflight.fingerprint(q) for q in self.queries})

    def test_swallowed_wage_adapter_failure_remains_unknown(self):
        state = json.loads(Path('public-research-state.json').read_bytes())
        plan = preflight.prepare_plan(state)
        query = dict(plan['queries'][0], kind='wage', phrase='couriers and messengers')
        plan = dict(plan, queries=[query])
        source = Sources()
        with patch.object(source, '_fetch_wage_table', side_effect=OSError('wage transport failed')):
            result = preflight.collect(plan, source, preflight.parse_page, max_anchors=0)
        self.assertTrue(any(row.get('kind') == 'wage' for row in result['retrieval_errors']))
        self.assertEqual(result.get('query_outcomes', {}).get(preflight.fingerprint(query)),
                         'RETRIEVAL_FAILED_UNKNOWN')

    def test_successor_keeps_failed_question_pending(self):
        failed = preflight.fingerprint(self.failed_search)
        readable = preflight.fingerprint(self.readable)
        published = dict(self.receipt, covered_queries=[failed, readable],
                         query_outcomes={failed: 'RETRIEVAL_FAILED_UNKNOWN',
                                         readable: 'READABLE_UNVERIFIED'})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'successor.json'
            step.prepare('.', path, self.source, history=(self.receipt, published,
                         self.receipt['ledger_sha256']))
            successor = json.loads(path.read_bytes())
        self.assertIn(self.failed_search, successor['queries'])
        self.assertNotIn(self.readable, successor['queries'])
        self.assertEqual(successor.get('query_outcomes', {}).get(failed), 'RETRIEVAL_FAILED_UNKNOWN')

    def test_receipt_has_no_raw_body_or_error(self):
        self.assertNotIn('Controlled content', self.raw)
        self.assertNotIn('controlled private error', self.raw)
        self.assertEqual(self.receipt['authority'], 'UNVERIFIED_FREE_PREPARATION_ONLY')
