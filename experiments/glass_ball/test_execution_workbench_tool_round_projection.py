"""Exact scoped round dispatch: same original history, no live transport."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_tools as tool
import execution_workbench_round as rounds
from execution_workbench_cli import dispatch
from execution_intelligence import _fingerprint
from test_execution_workbench_tool_compact import cases
from test_execution_workbench_sources import A,B

def replay():
    records=[]
    for fixture,mode,env,terms,opts in cases():
        choice=tool.prepare_tool_choice(*(env[k] for k in ("request","waves","profile","implementations","mappings")))
        samples=[("no_dispatch",[],{})]
        if mode=="quoted":
            tid=choice["criterion_links"]["provider_terms"]
            samples.extend([("fresh",[dict(task_id=tid,alternative="Provider X",urls=[B])],{B:"Synthetic terms"}),
                            ("retained",[dict(task_id=tid,alternative="Provider X",urls=[A])],{})])
        for scenario,leads,snapshots in samples:
            base=dict(operation="tool_choice_priority_round_snapshot",**env,terms=terms,
                      directives=leads,options=opts,search_snapshots={},source_snapshots=snapshots)
            with patch.object(tool,"_project_history",wraps=tool._project_history) as t,patch.object(rounds,"_project_history",wraps=rounds._project_history) as r:
                result=dispatch(base)
            records.append(dict(fixture=fixture,mode=mode,scenario=scenario,tool_projections=t.call_count,
                round_projections=r.call_count,full_digest=_fingerprint(result),execution_authorized=result["execution_authorized"]))
    return records

class ProjectionTests(unittest.TestCase):
    def test_changed_retained_findings_and_private_context_gate(self):
        from test_execution_workbench_pending_decisions import capture
        from test_execution_workbench_pending_recovery import C
        _,_,env,terms,opts=next(cases())
        req=env["request"];choice=tool.prepare_tool_choice(req,[],env["profile"],env["implementations"],[])
        wave=capture(req,[dict(task_id=choice["criterion_links"]["capability"],alternative="Provider X",urls=[C])],{C:"Adverse fixture"})
        wave["notes"][0]["classification"]="CONTRADICTS"
        base=dict(operation="tool_choice_priority_round_snapshot",**{**env,"waves":[wave]},terms=terms,
                  directives=[],options=opts,search_snapshots={},source_snapshots={})
        # Force the original shared round entry point; choice keeps the newly
        # projected finding and must use the corresponding second projection.
        def legacy(retained,request,validated,directives,/,**kwargs):
            return rounds._start(request,validated,directives,**kwargs)
        with patch.object(rounds,"_start_with_projection",side_effect=legacy):
            expected=dispatch(base)
        actual=dispatch(base)
        self.assertEqual(actual,expected)
        self.assertNotEqual(actual["choice"]["request"]["findings"],req["findings"])
        with self.assertRaises(ValueError):dispatch({**base,"options":{**opts,"retained":{}}})

    def test_full_round_exact_and_reused_history(self):
        expected=json.loads(Path(__file__).with_name("goal5_tool_round_projection_baseline.json").read_text())
        actual=replay()
        self.assertEqual([{k:v for k,v in r.items() if k!="round_projections"} for r in actual],
                         [{k:v for k,v in r.items() if k!="round_projections"} for r in expected])
        self.assertTrue(any(r["round_projections"] for r in expected))
        self.assertTrue(all(r["round_projections"]==0 for r in actual))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
