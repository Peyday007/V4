"""Exact same-input priority materialization, controlled mechanisms only."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_priority_round as owner
import execution_workbench_sources as sources
from execution_intelligence import _fingerprint
from test_execution_workbench_pending_recovery import fixture,Clock,SCOPES
from test_execution_workbench_pending_decisions import baseline

def replay():
    records=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            orig,policy=baseline(scope)
            for mode in ("normal","failed_parent","unreviewed_child"):
                args=orig[:5] if mode=="normal" else fixture(scope,mode)[0]
                for route in ("priority","literal"):
                    method=owner.prepare_priority if route=="priority" else owner.prepare_literal_priority
                    suffix=(*orig[5:],policy) if route=="priority" else (orig[5],policy)
                    current=args[0]
                    for stage in ("initial","repeat"):
                        with patch.object(owner,"_project_history",wraps=owner._project_history) as p:
                            result=method(current,*args[1:],*suffix)
                        prep=result if route=="priority" else result["preparation"]
                        assert prep
                        # All research/decision/recovery fields are included in this exact digest.
                        records.append(dict(fixture=scope[0],mode=mode,route=route,stage=stage,
                            projections=p.call_count,full_digest=_fingerprint(result),
                            same_supplemental=prep["request"].get("supplemental")==current.get("supplemental"),
                            pending_recovery=bool(prep.get("pending_recovery")),execution_authorized=result["execution_authorized"]))
                        current=prep["request"]
    return records

class ProjectionTests(unittest.TestCase):
    def test_exact_original_priority_output_and_projection_counts(self):
        baseline_rows=json.loads(Path(__file__).with_name("goal5_priority_projection_baseline.json").read_text())
        actual=replay();self.assertEqual(len(actual),36)
        self.assertEqual([{k:v for k,v in x.items() if k!="projections"} for x in actual],
                         [{k:v for k,v in x.items() if k!="projections"} for x in baseline_rows])
        for r in actual:self.assertEqual(r["projections"],1 if r["same_supplemental"] else 2)
        self.assertTrue(any(r["same_supplemental"] for r in actual))
        self.assertTrue(any(not r["same_supplemental"] for r in actual))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
