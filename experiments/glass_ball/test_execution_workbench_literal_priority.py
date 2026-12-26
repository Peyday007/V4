"""Synthetic exact extraction-to-priority handoff; no real opportunity."""
import unittest
import json
from unittest.mock import patch
from test_execution_workbench_pending_decisions import baseline,mutation,capture,SCOPES
from test_execution_workbench_numeric import BASIS
from test_execution_workbench_sources import inputs

class LiteralPriorityTests(unittest.TestCase):
    def test_direct_matches_competent_separate_route_and_validates_once(self):
        import execution_workbench_priority_round as owner
        from execution_workbench_numeric import extract_numeric_observations
        from execution_workbench_cli import dispatch
        for scope in SCOPES:
            for mode in ("clean","failed_parent","unmapped_child"):
                args,policy=baseline(scope) if mode=="clean" else mutation(scope,mode)
                evidence=extract_numeric_observations(*args[:6])
                manual=owner.prepare_priority(*args[:6],evidence["observations"],policy)
                with patch.object(owner,"_validate_history",wraps=owner._validate_history) as validates:
                    got=owner.prepare_literal_priority(*args[:6],policy)
                self.assertEqual(validates.call_count,1)
                self.assertEqual(got["preparation"],manual)
                self.assertEqual(got["extraction"]["extraction_fingerprint"],evidence["extraction_fingerprint"])
                self.assertEqual(got["extraction"]["observations"],evidence["observations"])
                self.assertNotIn("comparison",got["extraction"])
                self.assertFalse(got["execution_authorized"])
                env=dict(operation="prepare_literal_priority_round",**dict(zip(("request","waves","task_id","criteria","mappings","measures"),args[:6])),policy=policy)
                self.assertEqual(dispatch(env),got)
    
    def test_capacity_holds_all_context_and_rejects_invalid_policy(self):
        import execution_workbench_priority_round as owner
        req,ds=inputs();tid=ds[0]["task_id"];urls=[f"https://terms{i}.example/quoted" for i in range(7)]
        bodies={u:"; ".join(f"{i*80+j} USD per eligible unit per month" for j in range(80)) for i,u in enumerate(urls)}
        waves=[capture(req,[dict(ds[0],urls=[u])],{u:bodies[u]}) for u in urls]
        criteria=[dict(key="charge",question="Check stated charge",matched_basis="Same eligible unit and month",decision_consequence="Check cost ceiling")]
        mappings=[dict(criterion="charge",alternative="Owned",review_ids=[x["review_id"] for wave in waves for x in wave["collection"]["review_items"]],scope_match="MATCHED_CONTEXT")]
        args=(req,waves,tid,criteria,mappings,[dict(criterion="charge",basis=BASIS,baseline="Owned")])
        policy=dict(objective=req["scope"]["objective"],constraints=[dict(criterion="charge",basis=BASIS,operator="AT_MOST",threshold="10")])
        with patch.object(owner,"_materialize_priority",side_effect=AssertionError("capacity must not materialize")):
            held=owner.prepare_literal_priority(*args,policy)
        self.assertIsNone(held["preparation"])
        self.assertEqual(held["status"],"OBSERVATION_CAPACITY_DEFERRED")
        self.assertEqual(held["extraction"]["all_literal_candidate_count"],560)
        self.assertIn("decision_challenge",held["extraction"])
        self.assertFalse(held["execution_authorized"])
        with self.assertRaises(ValueError):owner.prepare_literal_priority(*args,dict(policy,objective="Different objective"))

def replay():
    from datetime import datetime,timezone
    from execution_intelligence import _fingerprint
    import execution_workbench_sources as sources
    import execution_workbench_decisions as decision
    import execution_workbench_priority_round as owner
    from execution_workbench_numeric import extract_numeric_observations
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return cls(2026,12,25,13,tzinfo=tz or timezone.utc)
    results=[]
    with patch.object(sources,"datetime",Clock):
        for i,scope in enumerate(SCOPES):
            for mode in ("clean","failed_parent","unmapped_child"):
                args,policy=baseline(scope) if mode=="clean" else mutation(scope,mode)
                with patch.object(decision,"_validate_history",wraps=decision._validate_history) as d, patch.object(owner,"_validate_history",wraps=owner._validate_history) as r:
                    extraction=extract_numeric_observations(*args[:6])
                    manual=owner.prepare_priority(*args[:6],extraction["observations"],policy)
                    parent_calls=d.call_count+r.call_count
                with patch.object(decision,"_validate_history",wraps=decision._validate_history) as d, patch.object(owner,"_validate_history",wraps=owner._validate_history) as r:
                    direct=owner.prepare_literal_priority(*args[:6],policy)
                    new_calls=d.call_count+r.call_count
                assert parent_calls==2 and new_calls==1
                assert direct["preparation"]==manual and not direct["execution_authorized"]
                reconstructed={**direct["extraction"],"comparison":direct["preparation"]["priority"]["numeric_comparison"]}
                assert reconstructed==extraction
                results.append(dict(fixture=i,mode=mode,baseline_preparation_digest=_fingerprint(manual),
                    direct_preparation_digest=_fingerprint(direct["preparation"]),extraction_digest=_fingerprint(extraction),
                    exact_extraction_reconstruction=True,history_validations_before=parent_calls,history_validations_after=new_calls,
                    manual_observation_rows_forwarded=len(extraction["observations"]),direct_observation_rows_forwarded=0,
                    exact_pending_and_deferral_routes=True,execution_authorized=False))
    return dict(protocol="goal5_matched_literal_priority_replay_v1",cases=results,exact_preparations=len(results),
        history_validations_before=sum(c["history_validations_before"] for c in results),
        history_validations_after=sum(c["history_validations_after"] for c in results),
        explicit_observation_rows_forwarded_before=sum(c["manual_observation_rows_forwarded"] for c in results),
        explicit_observation_rows_forwarded_after=0,actual_source_retrievals=0,actual_market_superiority_proven=False,
        timing_measured=False,execution_authorized=False)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
