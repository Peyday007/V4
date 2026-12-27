"""Exact compact tool receipts; all cases are synthetic, not recommendations."""
import copy
import json
import unittest
from unittest.mock import patch
import execution_workbench_sources as sources
from execution_workbench_tools import (prepare_tool_choice,start_tool_choice,map_tool_choice_context,
    compare_tool_terms)
from execution_workbench_cli import dispatch
from execution_workbench_round import complete
from test_execution_workbench_round import notes
from test_execution_workbench_tools import inputs
from test_execution_workbench_sources import Reader,A
from test_execution_workbench_pending_recovery import SCOPES,Clock,C
from test_execution_workbench_pending_decisions import capture
from test_execution_workbench_numeric import BASIS
from test_execution_workbench_priority_value import TIME
from test_execution_workbench import request

def size(x):return len(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())

def cases():
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            _,p,impls=inputs()
            req=request(*scope)
            prep=prepare_tool_choice(req,[],p,impls,[]);req=prep["request"]
            opts=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[])
            measures=[dict(criterion="quoted_pricing",basis=BASIS,baseline="Manual checklist"),
                      dict(criterion="published_limits",basis=TIME,baseline="Manual checklist")]
            policy=dict(objective=req["scope"]["objective"],constraints=[
                dict(criterion="quoted_pricing",basis=BASIS,operator="AT_MOST",threshold="10"),
                dict(criterion="published_limits",basis=TIME,operator="AT_LEAST",threshold="5")])
            rr=start_tool_choice(req,[],p,impls,[],directives=[dict(task_id=prep["criterion_links"]["quoted_pricing"],
                alternative="Provider X",urls=[A])],options=opts,source_reader=Reader({A:"12.50 USD per eligible unit per month"}))["round"]
            ns=notes(rr);done=complete(rr,ns,recheck_by="2027-01-01T00:00:00Z")
            rid=ns[0]["review_id"]
            mapped=map_tool_choice_context(done["next_request"],done["waves"],p,impls,[],[dict(review_id=rid,scope_match="MATCHED_CONTEXT")])
            obs=[dict(criterion="quoted_pricing",alternative="Provider X",review_id=rid,basis=BASIS,value="12.50")]
            samples=[("clean",req,[],[],[]),("quoted",done["next_request"],done["waves"],mapped["mappings"],obs)]
            for mode in ("failed_parent","captured_child"):
                task=prep["parent_task_id"] if mode.endswith("parent") else prep["criterion_links"]["capability"]
                waves=[capture(req,[dict(task_id=task,alternative="Provider X",urls=[C])],
                    {C:None if mode.startswith("failed") else "Captured fixture"},reviewed=False)]
                samples.append((mode,req,waves,[],[]))
            for mode,r,w,m,o in samples:
                env=dict(request=r,waves=w,profile=p,implementations=impls,mappings=m)
                terms=dict(measures=measures,observations=o,policy=policy)
                yield scope[0],mode,env,terms,opts

def replay():
    rows=[]
    for fixture,mode,env,terms,opts in cases():
        full=dispatch(dict(operation="compare_tool_terms",**env,**terms))
        small=dispatch(dict(operation="compare_tool_terms_compact",**env,**terms))
        assert dispatch(dict(operation="expand_tool_receipt",receipt=small))==full
        round_env=dict(**env,terms=terms,directives=[],options=opts,search_snapshots={},source_snapshots={})
        big_round=dispatch(dict(operation="tool_choice_priority_round_snapshot",**round_env))
        little_round=dispatch(dict(operation="tool_choice_priority_compact_round_snapshot",**round_env))
        assert dispatch(dict(operation="expand_tool_receipt",receipt=little_round))==big_round
        assert big_round["round"]["collection"] is None and not full["execution_authorized"]
        assert all(not x["execution_authorized"] for x in (small,little_round))
        assert size(small)<size(full) and size(little_round)<size(big_round)
        if "captured" in mode or "failed" in mode:
            assert full["choice"]["pending_recovery"]
        assert all(r["route"]=="ACTUAL_PERMISSION_RECEIPT_REQUIRED" for r in full["routes"] if r["criterion"]=="actual_permission")
        rows.append(dict(fixture=fixture,mode=mode,full_terms_bytes=size(full),compact_terms_bytes=size(small),
            full_round_bytes=size(big_round),compact_round_bytes=size(little_round),exact_reconstruction=True,source_reads=0))
    return dict(protocol="goal5_compact_tool_receipt_replay_v1",cases=rows,count=len(rows),actual_market_superiority_proven=False,execution_authorized=False)

class CompactTests(unittest.TestCase):
    def test_matched_full_content_across_mechanisms(self):
        self.assertEqual(replay()["count"],12)
    def test_actual_snapshot_dispatch_and_conditional_deferral_are_unchanged(self):
        from test_execution_workbench_sources import B
        _,_,env,terms,opts=next(row for row in cases() if row[1]=="quoted")
        choice=prepare_tool_choice(*(env[k] for k in ("request","waves","profile","implementations","mappings")))
        held=dict(task_id=choice["criterion_links"]["published_limits"],alternative="Provider X",urls=[B])
        allowed=dict(task_id=choice["criterion_links"]["provider_terms"],alternative="Provider X",urls=[B])
        base=dict(**env,terms=terms,directives=[held,allowed],options=opts,
                  search_snapshots={},source_snapshots={B:"Synthetic scope terms"})
        with patch.object(sources,"datetime",Clock):
            full=dispatch(dict(operation="tool_choice_priority_round_snapshot",**base))
            small=dispatch(dict(operation="tool_choice_priority_compact_round_snapshot",**base))
        self.assertEqual(dispatch(dict(operation="expand_tool_receipt",receipt=small)),full)
        self.assertEqual(full["deferred_directives"],[held])
        self.assertEqual(full["round"]["directives"],[allowed])
        with self.assertRaises(ValueError):
            dispatch(dict(operation="tool_choice_priority_compact_round_snapshot",**{**base,"directives":[held]}))

    def test_reject_corruption_and_ambiguous_references(self):
        from execution_intelligence import _fingerprint
        _,_,env,terms,opts=next(cases())
        compact=dispatch(dict(operation="compare_tool_terms_compact",**env,**terms))
        def check(changes, rehash=False):
            x=copy.deepcopy(compact);changes(x)
            if rehash:x["compact_fingerprint"]=_fingerprint({k:v for k,v in x.items() if k!="compact_fingerprint"})
            with self.assertRaises(ValueError):dispatch(dict(operation="expand_tool_receipt",receipt=x))
        check(lambda x:x.update(execution_authorized=True),True)
        check(lambda x:x.update(decision_challenge_location="elsewhere"),True)
        check(lambda x:x["receipt"]["routes"].clear())
        check(lambda x:x["receipt"]["routes"].clear(),True)
        check(lambda x:x["receipt"]["numeric_priority"]["numeric_comparison"].update(decision_challenge={}),True)
        check(lambda x:x.update(extra=True),True)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]: print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
