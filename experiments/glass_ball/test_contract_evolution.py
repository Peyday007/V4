import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('gate_for_test', ROOT/'.github/scripts/brain_gate.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def history(rows):
    return dict(claims={}, cycles=[], research_decisions=rows,
                investigations=dict(candidates={'source':{}}, decisions=rows, dossiers={'source':rows}))


def publish(ledger):
    raw = json.dumps(ledger).encode()
    with patch.object(gate, 'git', return_value=json.dumps(history([1,2])).encode()), \
         patch.object(Path, 'read_bytes', return_value=raw), \
         patch.object(gate.subprocess, 'check_output', return_value=raw):
        gate.publication('base')


class Evolution(unittest.TestCase):
    def test_history(self):
        for key in ('candidates','dossiers','decisions','research_decisions'):
            target = history([1,2])
            parent = target if key=='research_decisions' else target['investigations']
            parent[key] = {} if key=='candidates' else {'source':[2]} if key=='dossiers' else [2]
            with self.assertRaises(SystemExit, msg=key):
                publish(target)

    def test_append(self):
        publish(history([1,2,3]))

    def test_boundaries(self):
        policy = json.loads((ROOT/'.github/brain-objectives.json').read_bytes())
        for name in ('missing_digest','foreign_history','catalog','review_context',
                     'one_candidate_is_one_slot','shared_source_not_own_question',
                     'source_unlinked','unsupported_decision','exact_minimum',
                     'negative_evidence_preserved','truncated_quote'):
            self.assertIn('test_receipt_boundaries.Admission.test_'+name,policy.values())

    def run_case(self, body):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            (path/'probe.py').write_text('import unittest\nclass Case(unittest.TestCase):\n    def test_value(self):\n'+body)
            output = path/'result'
            r = subprocess.run([sys.executable,'-B','-c',gate.RUN,'probe',str(output)],cwd=d,
                               capture_output=True,text=True,timeout=15)
            return r.returncode, json.loads(output.read_text()) if output.exists() else None

    def test_subtests(self):
        self.assertEqual(self.run_case('        for n in (1,2):\n            with self.subTest(n=n): self.assertEqual(n,0)\n'),
                         (0,[['Case.test_value'],['Case.test_value']]))

    def test_false(self):
        self.assertNotEqual(self.run_case('        return False\n')[0],0)

    def test_controls(self):
        from test_contract_required_outcomes import trial, COLLECT
        import test_contract_required_outcomes as fixture
        with patch.object(fixture,'COLLECT',COLLECT+'    def test_control(self): self.assertEqual(words("a"),["a"])\n'):
            r=trial(quick=True,working=True)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)

    def test_engine(self):
        self.assertIsNotNone(importlib.util.find_spec('brain_challenge'))
        import brain_challenge as engine
        self.assertEqual(engine.self_test(), ['caught','survived','stale','invalid'])
