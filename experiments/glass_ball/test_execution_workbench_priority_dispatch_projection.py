"""Exact retained priority-to-round handoff across controlled mechanisms only."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_priority_round as owner
import execution_workbench_round as rounds
import execution_workbench_sources as sources
import execution_workbench_queries as queries
from execution_intelligence import _fingerprint
from execution_workbench_numeric import extract_numeric_observations
from test_execution_workbench_literal_dispatch import Clock,OPTIONS,CASE_SPECS,_fixture,Search,Reader,SCOPES,mutation

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
        fixtures=[(spec[0],args[:6],args[-1],urls,bodies)
                  for spec in CASE_SPECS for args,_,urls,_,bodies,_ in [_fixture(spec)]]
        for scope in SCOPES:
            for mode in ("failed_parent","unmapped_child"):
                args,policy=mutation(scope,mode);fixtures.append((scope[0]+":"+mode,args[:6],policy,{},{}))
        for label,args,policy,urls,bodies in fixtures:
            observations=extract_numeric_observations(*args)["observations"]
            for route in ("priority","literal"):
                current=args[0]
                # Both original and previously materialized inputs are represented.
                for stage in ("initial","repeat"):
                    active=(current,*args[1:]);s,r=Search(urls),Reader(bodies)
                    method=owner.start_priority if route=="priority" else owner.start_literal_priority
                    suffix=(observations,policy) if route=="priority" else (policy,)
                    with patch.object(owner,"_project_history",wraps=owner._project_history) as p,patch.object(rounds,"_project_history",wraps=rounds._project_history) as q:
                        output=method(*active,*suffix,directives=[],options=OPTIONS,search_reader=s,source_reader=r)
                    prep=output if route=="priority" else output["literal_priority"]["preparation"]
                    assert prep
                    rows.append(dict(fixture=label,route=route,stage=stage,preparation_projections=p.call_count,
                        round_projections=q.call_count,full_digest=_fingerprint(output),queries=list(s.calls),reads=list(r.calls),
                        execution_authorized=output["execution_authorized"]))
                    current=prep["request"]
    return rows

class ProjectionTests(unittest.TestCase):
    def test_original_complete_scope_dispatch_and_work_counts(self):
        baseline=json.loads(Path(__file__).with_name("goal5_priority_dispatch_projection_baseline.json").read_text())
        actual=replay()
        self.assertEqual(len(actual),40)
        self.assertEqual([{k:v for k,v in x.items() if k!="round_projections"} for x in actual],
                         [{k:v for k,v in x.items() if k!="round_projections"} for x in baseline])
        self.assertLess(sum(x["round_projections"] for x in actual),sum(x["round_projections"] for x in baseline))
        self.assertTrue(any(x["queries"] for x in actual))
        self.assertTrue(any(x["reads"] for x in actual))
    def test_private_projection_cannot_enter_public_options(self):
        with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
            args,_,urls,_,bodies,_=_fixture(CASE_SPECS[0]);policy=args[-1]
            for method,active in ((owner.start_priority,args),(owner.start_literal_priority,(*args[:6],policy))):
                with self.assertRaises((TypeError,ValueError)):
                    method(*active,directives=[],options={**OPTIONS,"retained":{}},search_reader=Search(urls),source_reader=Reader(bodies))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
