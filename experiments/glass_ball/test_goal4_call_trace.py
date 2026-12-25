"""Receipt-only metadata: transport retry IDs and measured intervals."""
import json
import os
import unittest
from unittest.mock import patch
from test_gpu_session import POD, sse
import self_hosted

class Trace(unittest.TestCase):
    def test_attempts_share_logical_id_and_trace_but_not_attempt_id(self):
        sent=[]
        recorded=[]
        replies=[sse('{"broken"','length'),sse('{"ok":true}')]
        def fake(req,timeout):
            sent.append(json.loads(req.data))
            return replies.pop(0)
        trace={'step':'read','candidate':'real_case','dossier_id':'id','session_id':'session'}
        with patch.dict(os.environ,{'GB2_LLM_KEY':'secret-value'}),patch.object(self_hosted,'urlopen',fake),patch.object(self_hosted,'_record',recorded.append),patch.object(self_hosted.time,'sleep'):
            got=self_hosted.complete(POD,'m','i',{'x':1},max_tokens=9,timeout=60,parse=json.loads,trace=trace)
        self.assertEqual(got,{'ok':True})
        self.assertEqual(len(recorded),2)
        self.assertEqual(recorded[0]['logical_call_id'],recorded[1]['logical_call_id'])
        self.assertEqual([r['attempt'] for r in recorded],[1,2])
        self.assertIn('error',recorded[0])
        self.assertNotIn('error',recorded[1])
        for r in recorded:
            self.assertEqual(r['trace'],trace)
            self.assertGreaterEqual(r['attempt_finished_monotonic_ns'],r['attempt_started_monotonic_ns'])
            self.assertGreaterEqual(r['attempt_finished_epoch_ns'],r['attempt_started_epoch_ns'])
            self.assertNotIn('secret-value',json.dumps(r))
        self.assertGreaterEqual(recorded[1]['attempt_started_monotonic_ns'],recorded[0]['attempt_finished_monotonic_ns'])
        self.assertNotIn('trace',sent[0])
        self.assertEqual(sent[0]['messages'][1]['content'],'{"x": 1}')

if __name__=='__main__':
    unittest.main()
