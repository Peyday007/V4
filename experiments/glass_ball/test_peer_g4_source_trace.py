"""Offline composition of retained G1 focus dispatch with G4 source and call telemetry.

All names, bodies, transport and review routing are synthetic test fixtures.
No authentication, commercial qualification, network, or GPU work occurs.
"""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import gpu_session as gpu
import market_sources
import self_hosted
from goal4_attempt_attribution import attribution
from reviewed_source_priority import ReviewedSources

class TelemetryComposition(unittest.TestCase):
    def test_focused_dispatch_preserved_and_retry_bound_to_dossier(self):
        frame = {'customer': 'operator', 'job': 'one service'}
        question = {'kind': 'web', 'phrase': 'operator service pricing',
                    'decision_target': 'dimension_unit_margin', 'to_learn': 'What does the operator pay?'}
        names = ['unreviewed', 'ready', 'wrong_scope']
        rows = {n: {'name': n, 'focus_question': dict(question), 'frame': dict(frame),
                    'focus_research_frame': dict(frame)} for n in names}
        rows['wrong_scope']['focus_research_frame']['customer'] = 'other buyer'
        reviewed = ReviewedSources.__new__(ReviewedSources)
        reviewed.rows = [({**question, 'candidate': n, 'buyer': 'operator', 'transaction': 'one service',
                           'question': question['to_learn']},
                          {'url': 'https://example.invalid/' + n}, {'question_sha256': n})
                         for n in ['ready', 'wrong_scope']]
        prepared = {'focus': {'names': names}, 'candidates': list(rows.values())}
        book = {'candidates': {n: {} for n in names}, 'dossiers': {}, 'decisions': {},
                'standing': {'version': gpu.investigation.VERSION, 'at': gpu.investigation.now(),
                             'costs': [], 'leads': [], 'stale': []}}
        ledger = {'investigations': book, 'claims': {}, 'cycles': []}
        invoked = []
        def prohibit_fetch(*args, **kwargs):
            raise AssertionError('network must never occur in this test')
        sources = market_sources.Sources(index=SimpleNamespace(pages=[], errors=[]), fetch=prohibit_fetch)
        def investigate(candidate, prior, ask, source_adapter, parse, **kwargs):
            invoked.append(candidate['name'])
            self.assertEqual(candidate['focus_research_frame'], frame)
            self.assertEqual(candidate['payer'], 'operator')
            self.assertEqual(candidate['value'], 'one service')
            self.assertEqual(kwargs['focus_question'], question)
            self.assertEqual(ask('read', 'synthetic test', {}, 30), {'answer': 1})
            return {'verdict': 'OPEN', 'reason': 'fixture only', 'result': None,
                    'stressed': None, 'findings': [], 'rounds': []}
        reply = iter([{'model': 'm', 'finish': 'length', 'content': '{'},
                      {'model': 'm', 'finish': 'stop', 'content': '{"answer":1}'}])
        calls = []
        with TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / 'out'
            out.mkdir()
            state = root / 'ledger.json'
            state.write_text(json.dumps(ledger))
            with patch.object(gpu.runtime, 'state_at', return_value=ledger), \
                 patch.object(gpu.runtime, 'commercial_model_maps', return_value={}), \
                 patch.object(gpu.investigation, 'legacy_contexts', return_value={}), \
                 patch.object(gpu.investigation, 'adopt'), \
                 patch.object(gpu.investigation, 'investigate', side_effect=investigate), \
                 patch.object(gpu.qualification, 'review_packets', return_value=[]), \
                 patch.object(gpu.market_sources, 'Sources', return_value=sources), \
                 patch.object(gpu, 'remaining', return_value=2000), \
                 patch.object(self_hosted, '_stream', side_effect=lambda *a: next(reply)), \
                 patch.object(self_hosted, '_record', side_effect=lambda row: calls.append(row)), \
                 patch.object(self_hosted.time, 'sleep'), \
                 patch.dict(os.environ, {'GB2_LLM_KEY': 'synthetic-only'}):
                observed = gpu.investigations(state, 'https://abcd1234efgh-8000.proxy.runpod.net/v1/chat/completions',
                                              'm', out, width=1, prepared=prepared, reviewed=reviewed)
            self.assertEqual(invoked, ['ready'])
            self.assertEqual([r['name'] for r in observed], ['ready'])
            dispatch = json.loads((out/'focus-dispatch.json').read_text())
            self.assertEqual((dispatch['ready_count'], dispatch['completed_count'],
                              dispatch['not_dispatched_count']), (1, 1, 2))
            self.assertEqual(dispatch['authority'], 'FOCUS_ROUTING_ACCOUNTING_ONLY_NOT_QUALIFICATION')
            row = observed[0]
            self.assertEqual(len(calls), 2)
            self.assertEqual(len({c['logical_call_id'] for c in calls}), 1)
            self.assertEqual([c['attempt'] for c in calls], [1, 2])
            self.assertEqual([c['trace'] for c in calls], [
                {'session_id': row['session_trace_id'], 'step': 'read', 'candidate': 'ready',
                 'dossier_id': row['dossier_trace_id']}] * 2)
            self.assertTrue(row['started_monotonic_ns'] <= calls[0]['attempt_started_monotonic_ns']
                            <= calls[1]['attempt_finished_monotonic_ns'] <= row['finished_monotonic_ns'])
            self.assertEqual(book['dossiers']['ready'][0]['throughput_trace_id'], row['dossier_trace_id'])
            measured = attribution(calls)['sessions'][row['session_trace_id']]
            self.assertEqual((measured['attempts'], measured['logical_calls'], measured['failed_attempts']), (2, 1, 1))
            self.assertEqual(measured['by_dossier'][0]['candidate'], 'ready')
            metrics = json.loads((out/'source-snapshot-metrics.json').read_text())
            self.assertEqual(metrics['live_fetches'], 0)
            self.assertIn('NOT_SEMANTIC_ADMISSION', metrics['authority'])

if __name__ == '__main__':
    unittest.main()
