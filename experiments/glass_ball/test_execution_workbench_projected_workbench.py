"""Controlled exact-output replay for consumers of locally built projections."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_priority_round as priority
import execution_workbench_tools as tool
import execution_workbench_retention as retention
import execution_workbench_sources as sources
from execution_intelligence import _fingerprint
from test_execution_workbench_pending_recovery import fixture, Clock, SCOPES
from test_execution_workbench_pending_decisions import baseline
from test_execution_workbench_tool_compact import cases

def measured(owner, call, label, retained):
    with patch.object(owner, "build", wraps=owner.build) as direct, patch.object(retention, "build", wraps=retention.build) as projected:
        result=call()
    return dict(label=label, retained=retained, digest=_fingerprint(result),
                direct_builds=direct.call_count, projected_builds=projected.call_count)

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            orig,policy=baseline(scope)
            for mode in ("normal","failed_parent","unreviewed_child"):
                args=orig[:5] if mode=="normal" else fixture(scope,mode)[0]
                for route in ("priority","literal"):
                    method=priority.prepare_priority if route=="priority" else priority.prepare_literal_priority
                    suffix=(*orig[5:],policy) if route=="priority" else (orig[5],policy)
                    rows.append(measured(priority,lambda:method(*args,*suffix),[scope[0],mode,route],bool(args[1])))
        for name,mode,env,terms,opts in cases():
            rows.append(measured(tool,lambda:tool.prepare_tool_choice(**env),[name,mode,"tool"],bool(env["waves"])))
    return rows

class ProjectedWorkbenchTests(unittest.TestCase):
    def test_original_receipts_and_one_fewer_retained_consumer_build(self):
        old=json.loads(Path(__file__).with_name("goal5_projected_workbench_baseline.json").read_text())
        updated=replay()
        self.assertEqual(len(old),30)
        self.assertEqual(len(updated),len(old))
        for before,after in zip(old,updated):
            with self.subTest(label=before["label"]):
                expected={**before,"direct_builds":before["direct_builds"]-int(before["retained"])}
                self.assertEqual(after,expected)
        self.assertTrue(any(not r["retained"] for r in updated))
        self.assertTrue(any(r["retained"] for r in updated))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
