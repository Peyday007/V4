"""Check exact owner workload projection, not protected renter or reviewer."""
import importlib.util
import os
import unittest
from pathlib import Path

PATH=os.environ.get('GOAL4_EXCLUSIVE_WORKLOAD')

@unittest.skipUnless(PATH,'exact owner workload projection required')
class ExclusiveWorkloadHandoff(unittest.TestCase):
    def test_actual_source_ready_count_is_not_paid_ready(self):
        spec=importlib.util.spec_from_file_location('exclusive_gate',Path(PATH))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        # The actual fresh protected prepare 51833510916 had 30 source-ready out of 36.
        self.assertEqual(module.workload_decision(30,36,25)['decision'],'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY')
        out=module.source_only_workload(30,36,25)
        self.assertEqual(out['source_ready'],30)
        self.assertEqual(out['reviewed_ready'],0)
        self.assertEqual(out['required_ready'],27)
        self.assertEqual(out['decision'],'HOLD_MISSING_AUTHENTICATED_EXCLUSIVE_TASK_REVIEW')
        self.assertFalse(out['rental_authorized'])
        for ready,total,minutes in ((8,10,90),(8,8,90),(36,36,25),(0,36,25)):
            self.assertNotEqual(module.source_only_workload(ready,total,minutes)['decision'],'WORKLOAD_SUFFICIENT_ESTIMATE_ONLY')
        with self.assertRaises(ValueError):module.source_only_workload(37,36,25)

    def test_paid_module_cli_preserves_exact_source_route_but_holds(self):
        # Controlled transport fixture, not a protected authentication receipt or live result.
        import json
        import subprocess
        import sys
        import tempfile
        from test_goal4_reviewed_source_priority import ReviewRoutingTest
        t=ReviewRoutingTest();t.setUp()
        query=dict(t.query,to_learn='What are the supplier terms?')
        t.bundle['focus']={'names':['candidate']}
        t.bundle['candidates'][0].update(focus_question=query,queries=[query])
        for q in t.items:q['question']=query['to_learn']
        t.rebind()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,obj in [('bundle',t.bundle),('request',t.req),('summary',t.summary)]:
                (root/name).write_text(json.dumps(obj))
            cmd=[sys.executable,'-m','reviewed_source_priority',*sum(
                ([f'--{name}',str(root/name)] for name in ('bundle','request','summary')),[])]
            env=dict(os.environ,PYTHONPATH=str(Path(PATH).parent))
            source=subprocess.run(cmd,cwd=root,env=env,capture_output=True,text=True)
            self.assertEqual(source.returncode,0,source.stderr)
            self.assertEqual(json.loads(source.stdout)['routing_pairs'],2)
            paid=subprocess.run(cmd+['--require-workload-minutes','25'],cwd=root,env=env,capture_output=True,text=True)
            self.assertNotEqual(paid.returncode,0)
            receipt=json.loads(paid.stdout)
            self.assertEqual(receipt['source_ready_names'],['candidate'])
            self.assertEqual(receipt['workload']['source_ready'],1)
            self.assertEqual(receipt['ready_names'],[])
            self.assertEqual(receipt['deferred_names'],['candidate'])
