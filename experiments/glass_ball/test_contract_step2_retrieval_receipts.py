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
"""Exercise the actual search retry loop offline, with controlled provider responses."""
import socket
import unittest
from unittest.mock import patch

import market_sources as market
import research_preflight as preflight


class RetryClassification(unittest.TestCase):
    providers = {'web': 'web_search', 'filing': 'filings', 'contracts': 'contracts'}
    lead = dict(kind='web', url='https://example.invalid/van', title='Courier delivery terms')

    def collect(self, kind, responses, read=None):
        query = dict(kind=kind, phrase='couriers and messengers', candidates=['courier'],
                     decision_target='rate', to_learn='What is the delivery rate?')
        plan = dict(queries=[query], candidates=[dict(name='courier', queries=[query])])
        source = market.Sources()
        provider = (patch.object(source, '_fetch_wage_table', side_effect=responses)
                    if kind == 'wage' else patch.object(market, self.providers[kind], side_effect=responses))
        with patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connection')), \
             patch.object(source, '_search_publisher', return_value=[]), provider as adapter, \
             patch.object(source, 'read', side_effect=[read] if read else AssertionError('unexpected read')):
            result = preflight.collect(plan, source, preflight.parse_page, max_anchors=0)
        self.assertEqual(adapter.call_count, len(responses))
        self.assertEqual(result['decision_evidence_readiness'], 'NOT_VERIFIED')
        observed = source.web_search_observation(query) or source.record_search_observation(query)
        if kind != 'wage':
            expected = 'INCOMPLETE' if isinstance(responses[-1], OSError) else 'COMPLETE'
            self.assertEqual(observed['status'], expected)
        self.assertEqual(len(result['retrieval_errors']),
                         sum(isinstance(r, OSError) for r in responses) + int(isinstance(read, OSError)))
        self.assertIsInstance(result.get('query_outcomes'), dict)
        return result['query_outcomes'].get(preflight.fingerprint(query))

    def recovered(self, kind):
        self.assertEqual(self.collect(kind, [OSError('transient'), []]), 'NO_READABLE_SOURCE_UNKNOWN')

    def test_web_recovered_empty(self):
        self.recovered('web')

    def test_filing_recovered_empty(self):
        self.recovered('filing')

    def test_contracts_recovered_empty(self):
        self.recovered('contracts')

    def test_completed_empty(self):
        for kind in self.providers:
            with self.subTest(kind=kind):
                self.assertEqual(self.collect(kind, [[]]), 'NO_READABLE_SOURCE_UNKNOWN')

    def test_exhausted(self):
        for kind in self.providers:
            with self.subTest(kind=kind):
                self.assertEqual(self.collect(kind, [OSError('first'), OSError('second')]),
                                 'RETRIEVAL_FAILED_UNKNOWN')

    def test_wage_failure(self):
        self.assertEqual(self.collect('wage', [OSError('table unavailable')]), 'RETRIEVAL_FAILED_UNKNOWN')

    def test_failed_read_after_retry(self):
        self.assertEqual(self.collect('web', [OSError('transient'), [self.lead]], OSError('read failed')),
                         'RETRIEVAL_FAILED_UNKNOWN')

    def test_readable_after_retry(self):
        self.assertEqual(self.collect('web', [OSError('transient'), [self.lead]],
                                      'Delivery is billed at a flat rate. ' * 24), 'READABLE_UNVERIFIED')



"""Offline V4 successor receipt contract. Run with experiments/glass_ball on PYTHONPATH."""
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import research_preflight as pf
import step2_public_prepare as step


class SuccessorCoverage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        ledger = dict(investigations=dict(candidates={'installation':{}}, dossiers={}, decisions=[]))
        raw = json.dumps(ledger).encode()
        (self.root/'public-research-state.json').write_bytes(raw)
        catalog = Path(step.__file__).with_name('research-tick.json').read_bytes()
        status = dict(investigations=[dict(name='installation')], ledger_sha256=hashlib.sha256(raw).hexdigest(),
                      source_catalog_sha256=hashlib.sha256(catalog).hexdigest())
        (self.root/'public-research-status.json').write_text(json.dumps(status))
        questions = [dict(kind='web',phrase=task+' payment terms',decision_target='dimension_cash_timing')
                     for task in ('installation','delivery')]
        self.plan = dict(protocol='gb2_cpu_preflight_v1', ledger_fingerprint=pf.fingerprint(ledger),
                         candidates=[dict(name='installation',queries=questions)],
                         queries=[dict(q,candidates=['installation']) for q in questions],
                         commercial_screening={'installation':dict(dimensions=list(range(20)))})
        self.good, self.bad = map(pf.fingerprint,self.plan['queries'])
        self.first = self.cycle(fail_delivery=True)
        self.assertEqual(self.first['covered_queries'],[self.good])
        # Keep reader inputs independent of whether this revision has a disposition writer.
        self.written = deepcopy(self.first)
        self.expected = {self.good:'READABLE_UNVERIFIED', self.bad:'RETRIEVAL_FAILED_UNKNOWN'}
        self.first['query_outcomes'] = self.expected.copy()

    def test_writer(self):
        self.assertEqual(self.written.get('query_outcomes'), self.expected)
        self.assertEqual(self.cycle(self.written).get('query_outcomes'),{self.bad:'READABLE_UNVERIFIED'})

    def cycle(self, previous=None, fail_delivery=False):
        class Offline:
            def search(self, question):
                task = question['phrase'].split()[0]
                if fail_delivery and task == 'delivery':
                    raise OSError('offline transport failure')
                return [dict(kind='web',url='https://example.invalid/'+task,
                             title=question['phrase'],snippet=question['phrase'])]
            def read(self, item, parse):
                return 'The property manager pays $300 per completed fitting.'

        history = None if previous is None else (self.first,previous,self.first['ledger_sha256'])
        path = self.root/'receipt.json'
        path.unlink(missing_ok=True)
        with patch.object(pf,'prepare_plan',return_value=deepcopy(self.plan)), redirect_stdout(io.StringIO()):
            step.prepare(self.root,path,Offline(),history=history)
        return json.loads(path.read_bytes())

    def expect_retry(self, prior):
        successor = self.cycle(prior)
        self.assertEqual(successor['queries'], self.plan['queries'][1:],
                         'retry the unsupported delivery question without repeating installation')
        self.assertEqual(successor['historically_carried_queries'],1)
        self.assertEqual(successor['covered_queries'],sorted([self.good,self.bad]))

    def test_missing_current_outcome(self):
        prior = deepcopy(self.first)
        prior['covered_queries'].append(self.bad)
        del prior['query_outcomes'][self.bad]
        self.expect_retry(prior)

    def test_claimed_readable_without_source(self):
        prior = deepcopy(self.first)
        prior['covered_queries'].append(self.bad)
        prior['query_outcomes'][self.bad] = 'READABLE_UNVERIFIED'
        self.expect_retry(prior)

    def test_explicit_failure(self):
        prior = deepcopy(self.first)
        prior['covered_queries'].append(self.bad)
        self.expect_retry(prior)

    def test_normal(self):
        self.expect_retry(self.first)

    def test_legacy(self):
        legacy = deepcopy(self.first)
        del legacy['query_outcomes']
        self.expect_retry(legacy)

    def test_inherited(self):
        second = self.cycle(self.first)
        self.assertEqual(second['queries'],self.plan['queries'][1:])

        self.assertEqual(set(second['covered_queries']),{self.good,self.bad})
        third = self.cycle(second)
        self.assertEqual(third['historically_carried_queries'],2)
        self.assertEqual(third['queries'],[])
        self.assertEqual(third['attempted'],0)



    def test_direct_contradiction(self):
        old = deepcopy(self.first)
        old['query_outcomes'][self.good] = 'RETRIEVAL_FAILED_UNKNOWN'
        self.assertEqual(step.advance(self.plan, old, old['ledger_sha256'])[1], 0)

    def test_missing_disposition_with_old_source(self):
        old = deepcopy(self.first)
        del old['query_outcomes'][self.good]
        self.assertEqual(step.advance(self.plan, old, old['ledger_sha256'])[1], 0)

    def test_bad_digest(self):
        for digest in ('a','z'*64,1,None):
            with self.subTest(digest=digest):
                old = deepcopy(self.first)
                old['source_checks'][0]['text_sha256'] = digest
                self.assertEqual(step.advance(self.plan, old, old['ledger_sha256'])[1],0)

    def test_summary_only(self):
        summary = {k:self.first[k] for k in ('covered_queries','ledger_sha256','routing_sha256','authority')}
        self.expect_retry(summary)

    def test_omitted_query(self):
        second = self.cycle(self.first)
        for verdict in ('RETRIEVAL_FAILED_UNKNOWN','NO_READABLE_SOURCE_UNKNOWN','READABLE_UNVERIFIED'):
            with self.subTest(verdict=verdict):
                second['query_outcomes'] = {self.good:verdict,self.bad:'READABLE_UNVERIFIED'}
                third = self.cycle(second)
                self.assertEqual(third['queries'],self.plan['queries'][:1])

    def test_digest_mutation(self):
        import brain_challenge as challenge
        def check():
            return challenge.run_cases('missing_digest')
        self.assertEqual(check(), 'survived')
        self.assertEqual(challenge.experiment(*challenge.CASES['missing_digest'],check),'caught')
        self.assertEqual(check(), 'survived')
