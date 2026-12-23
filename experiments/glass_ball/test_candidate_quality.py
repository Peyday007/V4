import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import candidate_quality as q
import runtime

class CandidateQualityTest(unittest.TestCase):
    def answers(self):
        return {'answers':[dict(id=c['id'],**dict(zip(q.FIELDS,c['answer']))) for c in q.CASES]}
    def test_hidden_answers_never_enter_model_prompt(self):
        calls=[]
        def infer(args,instruction,data,**kw):
            calls.append(copy.deepcopy(data))
            return self.answers()
        receipt=q.run(SimpleNamespace(model='test',inference_timeout=300),infer)
        self.assertEqual(len(calls),3)
        self.assertTrue(all('answer' not in c for data in calls for c in data['cases']))
        self.assertEqual(receipt['direct_closed']['total'],18)
        self.assertEqual(receipt['decomposed_closed']['total'],18)
        self.assertFalse(receipt['commercial_qualification'])
        self.assertTrue(all(not h['has_required_structure'] for h in receipt['direct_open']))
    def test_no_duplicate_or_boolean_answers_and_no_false_pass(self):
        data=self.answers();data['answers'].append(data['answers'][0]);data['answers'][1]['condition']=False
        r=q.score_closed(data)
        self.assertEqual(r['total'],14)
        self.assertFalse(r['checks'][0]['valid_unique_answer'])
    def test_failure_and_checkpoint_do_not_invent_answer(self):
        snapshots=[]
        def fail(*a,**kw):raise ValueError('local timeout')
        receipt=q.run(SimpleNamespace(model='test'),fail,checkpoint=lambda x:snapshots.append(copy.deepcopy(x)))
        self.assertFalse(receipt['complete'])
        self.assertEqual(receipt['direct_closed']['total'],0)
        self.assertEqual(len(receipt['runs']),3)
        self.assertTrue(all('error' in r for r in snapshots[-1]['runs'].values()))
    def test_once_only_preserves_real_ledger_and_does_not_qualify(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d)/'state.json';before={'claims':{'actual':{'quote':'retained'}},'cycles':[{'id':'old'}]}
            state.write_text(json.dumps(before))
            args=SimpleNamespace(state=str(state),model='test',inference_timeout=300)
            with patch.object(runtime,'ask',return_value=self.answers()) as infer:
                runtime.run_candidate_quality_once(args);runtime.run_candidate_quality_once(args)
                self.assertEqual(infer.call_count,3)
            after=runtime.state_at(state)
            self.assertEqual(after['claims'],before['claims'])
            self.assertEqual(after['cycles'],before['cycles'])
            self.assertEqual(len(after['candidate_quality_benchmarks']),1)
            self.assertFalse(next(iter(after['candidate_quality_benchmarks'].values()))['commercial_qualification'])

if __name__=='__main__':unittest.main()
