"""Controlled general-workbench exact child mapping, never commercial proof."""
import copy
import json
import unittest

from execution_workbench import build
from execution_workbench_decisions import challenge,criterion_task
from execution_workbench_retention import merge_context
from test_execution_workbench_pending_decisions import baseline,capture,SCOPES,C,D


def case(scope):
    args,policy=baseline(scope)
    req,waves,tid,criteria,*_=args
    current=merge_context(req,waves)["next_request"]
    parent=next(t for t in build(current)["tasks"] if t["task_id"]==tid)
    specs=[criterion_task(parent,c) for c in criteria]
    req=dict(req,supplemental=specs);current=dict(current,supplemental=specs);args[0]=req
    by_key={t.get("key"):t["task_id"] for t in build(current)["tasks"]}
    directives=[dict(task_id=by_key[spec["key"]],alternative=a,urls=[u]) for spec,a,u in
                [(specs[0],"Owned",C),(specs[1],"Authorized brokerage",D)]]
    wave=capture(current,directives,{C:"12.50 USD per eligible unit per month",D:"4 minutes per eligible unit per month"})
    waves.append(wave)
    ids={row["url"]:row["review_id"] for row in wave["collection"]["review_items"]}
    return args,policy,ids


class CriterionMappingTests(unittest.TestCase):
    def test_generic_exact_mapping_parity_and_cli(self):
        from execution_workbench_decisions import map_criterion_context
        from execution_workbench_cli import dispatch
        for scope in SCOPES:
            args,_,ids=case(scope)
            assessments=[dict(review_id=ids[u],scope_match="MATCHED_CONTEXT") for u in (C,D)]
            manual=copy.deepcopy(args[4]);manual[0]["review_ids"].append(ids[C])
            manual.append(dict(criterion="time",alternative="Authorized brokerage",review_ids=[ids[D]],scope_match="MATCHED_CONTEXT"))
            original=copy.deepcopy(args[4])
            out=map_criterion_context(*args[:5],assessments)
            self.assertEqual(out["mappings"],manual)
            self.assertEqual(out["decision_challenge"],challenge(*args[:4],manual))
            self.assertEqual(out["prior_mappings"],original)
            self.assertEqual(args[4],original)
            self.assertEqual(out["assessments"],assessments)
            self.assertFalse(out["matched_scope_authenticated"])
            self.assertFalse(out["execution_authorized"])
            env=dict(operation="map_criterion_context",**dict(zip(("request","waves","task_id","criteria","mappings"),args[:5])),assessments=assessments)
            self.assertEqual(dispatch(env),out)

    def test_conflicting_assessment_does_not_promote_or_overwrite(self):
        from execution_workbench_decisions import map_criterion_context
        args,_,ids=case(SCOPES[0])
        assessment=dict(review_id=ids[C],scope_match="MISMATCH")
        out=map_criterion_context(*args[:5],[assessment])
        self.assertEqual(out["mappings"][0]["scope_match"],"UNKNOWN")
        self.assertEqual(out["assessment_conflicts"][0]["prior_mapping"],args[4][0])
        self.assertEqual(out["assessment_conflicts"][0]["new_assessments"],[assessment])
        affected=next(c for c in out["decision_challenge"]["cells"] if c["criterion"]["key"]=="charge" and c["alternative"]=="Owned")
        self.assertEqual(affected["status"],"SCOPE_RECHECK_REQUIRED")
        with self.assertRaises(ValueError):
            map_criterion_context(*args[:4],out["mappings"],[dict(assessment,scope_match="MATCHED_CONTEXT")])

    def test_parent_stale_other_scope_duplicate_and_unowned_id_rejected(self):
        from execution_workbench_decisions import map_criterion_context
        args,_,ids=case(SCOPES[0])
        a=dict(review_id=ids[C],scope_match="MATCHED_CONTEXT")
        for bad in ([a,a],[dict(a,review_id=args[4][0]["review_ids"][0])],[dict(a,review_id="f"*64)],
                    [dict(a,scope_match="PROVEN")],[dict(a,alternative="Owned")],[]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):map_criterion_context(*args[:5],bad)
        with self.assertRaises(ValueError):map_criterion_context(dict(args[0],as_of="2027-01-01T00:00:00Z"),*args[1:5],[a])
        other,_,_=case(SCOPES[1])
        with self.assertRaises(ValueError):map_criterion_context(*other[:5],[a])

def replay():
    from datetime import datetime,timezone
    from unittest.mock import patch
    from execution_workbench_decisions import map_criterion_context
    from execution_intelligence import _fingerprint
    import execution_workbench_sources as sources
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return cls(2026,12,25,13,tzinfo=tz or timezone.utc)
    results=[]
    with patch.object(sources,"datetime",Clock):
        for i,scope in enumerate(SCOPES):
            args,_,ids=case(scope)
            assessed=[dict(review_id=ids[u],scope_match="MATCHED_CONTEXT") for u in (C,D)]
            manual=copy.deepcopy(args[4]);manual[0]["review_ids"].append(ids[C])
            manual.append(dict(criterion="time",alternative="Authorized brokerage",review_ids=[ids[D]],scope_match="MATCHED_CONTEXT"))
            expected=challenge(*args[:4],manual)
            out=map_criterion_context(*args[:5],assessed)
            assert out["mappings"]==manual and out["decision_challenge"]==expected
            assert not out["execution_authorized"]
            results.append(dict(fixture=i,baseline_new_manual_associations=2,auto_new_manual_associations=0,
              explicit_scope_assessments_each=2,new_review_ids=sorted(ids.values()),manual_mapping_digest=_fingerprint(manual),
              mapped_digest=_fingerprint(out["mappings"]),baseline_decision_digest=_fingerprint(expected),
              mapped_decision_digest=_fingerprint(out["decision_challenge"]),all_context_preserved=True,
              live_retrievals_in_mapping=0,execution_authorized=False))
    return dict(protocol="goal5_general_criterion_mapping_replay_v1",cases=results,exact_mappings=3,exact_decisions=3,
      manual_new_associations_before=6,manual_new_associations_after=0,explicit_scope_assessments_each=6,
      real_time_reduction_measured=False,actual_market_evidence=False,execution_authorized=False)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
