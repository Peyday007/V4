import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import step2_public_prepare as step
import research_preflight as pf
import gpu_session


class Refill(unittest.TestCase):
    def test_only_own_readable_unchanged_questions_move(self):
        questions = [dict(kind='web', phrase=str(i), decision_target='scope', candidates=['A'])
                     for i in range(40)]
        questions[1]['candidates'].append('B')
        plan = dict(queries=questions, ledger_fingerprint='new', scope='original')
        row = dict(candidate='A', kind='web', phrase='0', decision_target='scope', text_sha256='a'*64)
        receipt = dict(queries=questions[:36], attempted=36, authority='UNVERIFIED_FREE_PREPARATION_ONLY',
                       ledger_sha256='old', routing_sha256=step.routing_hash(dict(plan,ledger_fingerprint='old')),
                       source_checks=[row, dict(row,phrase='1'), dict(row,phrase='2',decision_target='other')])
        advanced, count = step.advance(plan, receipt, 'old')
        self.assertEqual(count, 1)
        self.assertEqual(advanced['queries'], questions[1:] + questions[:1])
        self.assertEqual(step.advance(plan,receipt,'wrong'),(plan,0))
        changed = dict(plan,scope='new buyer')
        self.assertEqual(step.advance(changed,receipt,'old'),(changed,0))
        for bad in (None, dict(receipt,authority='PAID'), dict(receipt,attempted=35),
                    dict(receipt,queries=questions[1:37])):
            self.assertEqual(step.advance(plan,bad,'old'),(plan,0))

    def test_receipt_reopens_without_publishing_pages_or_changing_readiness(self):
        class Sources:
            def search(self,q):
                return [dict(kind='web',url='https://example.org/test',title=q['phrase'],snippet=q['phrase'])]
            def read(self,item,parse):
                return 'private-body-marker ' * 60

        with TemporaryDirectory() as folder:
            receipt = Path(folder)/'receipt.json'
            packet = Path(folder)/'packet.json'
            ledger = json.loads(Path('public-research-state.json').read_text())
            step.prepare('.', receipt, Sources(), packet=packet)
            first = json.loads(receipt.read_text())
            self.assertNotIn('private-body-marker',receipt.read_text())
            restored = gpu_session.load_prepared(packet,ledger)
            self.assertEqual(first['packet_sha256'],pf.fingerprint(restored))
            with self.assertRaises(ValueError):
                pf.require_decision_readiness(restored,1)
            with self.assertRaises(ValueError):
                gpu_session.load_prepared(packet,dict(ledger,changed=True))
            if restored['query_count'] >= 72:
                step.prepare('.', receipt, Sources(),first,first['ledger_sha256'],packet)
                second = json.loads(receipt.read_text())
                self.assertEqual(second['attempted'],36)
                self.assertGreater(second['carried_readable_queries'],0)
                self.assertNotEqual(second['queries'],first['queries'])
