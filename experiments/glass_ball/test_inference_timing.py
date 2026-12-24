import unittest
import io
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch
import compare_local_reasoning as c
import inference_timing as t

class TimingTest(unittest.TestCase):
    def test_prior_failure_prevented(self):
        p=t.plan(1903,2706)
        self.assertGreater(p['measured_budget_seconds'],420)
        self.assertGreaterEqual(p['timeout_seconds'],p['measured_budget_seconds'])
        self.assertEqual(p['timeout_seconds'],900)
    def test_larger_requested_work_gets_more_time(self):
        self.assertGreater(t.plan(1903,3906)['timeout_seconds'],900)
    def test_context_infeasible_stops_before_inference(self):
        with self.assertRaisesRegex(ValueError,'CONTEXT_INFEASIBLE'):
            t.plan(6000,3000)
    def test_remaining_budget_prevents_known_cancellation(self):
        with self.assertRaisesRegex(ValueError,'WORKFLOW_BUDGET_INFEASIBLE'):
            t.plan(1903,2706,remaining_seconds=950)
    def test_retry_only_on_measured_slower_throughput(self):
        p=t.plan(1903,2706)
        self.assertIsNone(t.recovery_plan(p,{'tokens':200,'tps':6.0}))
        self.assertIsNone(t.recovery_plan(p,{'tokens':20,'tps':3.0}))
        r=t.recovery_plan(p,{'tokens':500,'tps':3.0},remaining_seconds=3000)
        self.assertGreater(r['timeout_seconds'],p['timeout_seconds'])
        with self.assertRaisesRegex(ValueError,'WORKFLOW_BUDGET_INFEASIBLE'):
            t.recovery_plan(p,{'tokens':500,'tps':3.0},remaining_seconds=1000)
    def test_adapter_retries_only_with_larger_measured_budget(self):
        calls=[]
        def request(path,body,timeout):
            calls.append((path,timeout))
            if len(calls)==1:raise TimeoutError('synthetic slow call')
            return {'model':'test','choices':[{'finish_reason':'stop','message':{'content':'{"hypotheses":[]}'}}]}
        with patch.object(c,'_prompt_token_count',return_value=(1903,True)),patch.object(c,'_remaining_time',return_value=3000),patch.object(c,'_new_progress',return_value={'tokens':500,'tps':3.0}),patch.object(c,'_post_local',side_effect=request),redirect_stdout(io.StringIO()):
            result=c.local_reasoning(SimpleNamespace(model='test',local_chat_url=c.LOOPBACK),'fixture',{},max_tokens=1050)
        self.assertEqual(result,{'hypotheses':[]})
        self.assertEqual(len(calls),2)
        self.assertGreater(calls[1][1],calls[0][1])
    def test_adapter_does_not_retry_without_measured_slowdown(self):
        with patch.object(c,'_prompt_token_count',return_value=(1903,True)),patch.object(c,'_remaining_time',return_value=3000),patch.object(c,'_new_progress',return_value={'tokens':500,'tps':6.0}),patch.object(c,'_post_local',side_effect=TimeoutError('synthetic timeout')) as request,redirect_stdout(io.StringIO()):
            with self.assertRaises(TimeoutError):
                c.local_reasoning(SimpleNamespace(model='test',local_chat_url=c.LOOPBACK),'fixture',{},max_tokens=1050)
        self.assertEqual(request.call_count,1)
    def test_read_only_telemetry_extraction(self):
        p=t.last_generation_rate('task 0 | n_gen =   100, tg =   6.65 t/s\ntask 12 | n_gen = 200, tg = 3.50 t/s')
        self.assertEqual(p,{'task':'12','tokens':200,'tps':3.5})

if __name__=='__main__':unittest.main()
