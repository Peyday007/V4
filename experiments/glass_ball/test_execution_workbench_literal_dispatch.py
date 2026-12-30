"""Controlled exact literal-to-dispatch comparisons; no external research."""
import json
import unittest
from datetime import datetime,timezone
from unittest.mock import patch

import execution_workbench_priority_round as owner
import execution_workbench_numeric as numeric
import execution_workbench_sources as sources
import execution_workbench_queries as queries
from execution_intelligence import _fingerprint
from execution_workbench_numeric import extract_numeric_observations
from execution_workbench_priority_benchmark import CASE_SPECS,_fixture,Search,Reader
from test_execution_workbench_pending_decisions import capture,baseline,mutation,SCOPES
from test_execution_workbench_numeric import BASIS
from test_execution_workbench_sources import inputs

OPTIONS=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=36,anchors=[],dispatch_scope="EXACT_PRIORITY_CRITERIA")
KEYS=("request","waves","task_id","criteria","mappings","measures")

class Clock(datetime):
    @classmethod
    def now(cls,tz=None):return cls(2026,12,25,13,tzinfo=tz or timezone.utc)

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
        fixtures=[(spec[0],args[:6],args[-1],urls,bodies)
                  for spec in CASE_SPECS for args,_,urls,_,bodies,_ in [_fixture(spec)]]
        for scope in SCOPES:
            for mode in ("failed_parent","unmapped_child"):
                args,policy=mutation(scope,mode)
                fixtures.append((scope[0]+":"+mode,args[:6],policy,{},{}))
        for label,args,policy,urls,bodies in fixtures:
            s1,s2=Search(urls),Search(urls);r1,r2=Reader(bodies),Reader(bodies)
            with patch.object(numeric,"_validate_history",wraps=numeric._validate_history) as d,patch.object(owner,"_validate_history",wraps=owner._validate_history) as p:
                extraction=extract_numeric_observations(*args)
                old=owner.start_priority(*args,extraction["observations"],policy,directives=[],options=OPTIONS,search_reader=s1,source_reader=r1)
                old_calls=d.call_count+p.call_count
            with patch.object(numeric,"_validate_history",wraps=numeric._validate_history) as d,patch.object(owner,"_validate_history",wraps=owner._validate_history) as p:
                new=owner.start_literal_priority(*args,policy,directives=[],options=OPTIONS,search_reader=s2,source_reader=r2)
                new_calls=d.call_count+p.call_count
            reconstructed={**new["literal_priority"]["preparation"],**new["dispatch"]}
            assert reconstructed==old
            assert {**new["literal_priority"]["extraction"],"comparison":old["priority"]["numeric_comparison"]}==extraction
            assert s1.calls==s2.calls and r1.calls==r2.calls
            assert old_calls==2 and new_calls==1 and not new["execution_authorized"]
            rows.append(dict(fixture=label,exact_dispatch=True,exact_extraction=True,query_count=len(s1.calls),read_count=len(r1.calls),
                old_history_validations=old_calls,new_history_validations=new_calls,forwarded_observation_rows_before=len(extraction["observations"]),
                forwarded_observation_rows_after=0,exact_dispatch_digest=_fingerprint(old),exact_query_vector=True,exact_read_vector=True))
    return dict(protocol="goal5_literal_focused_dispatch_replay_v1",cases=rows,exact_cases=len(rows),
        old_history_validations=sum(r["old_history_validations"] for r in rows),new_history_validations=sum(r["new_history_validations"] for r in rows),
        forwarded_observation_rows_before=sum(r["forwarded_observation_rows_before"] for r in rows),forwarded_observation_rows_after=0,
        queries_each=sum(r["query_count"] for r in rows),reads_each=sum(r["read_count"] for r in rows),
        actual_market_superiority_proven=False,execution_authorized=False)

class LiteralDispatchTests(unittest.TestCase):
    def test_full_dispatch_parity_and_one_history_validation(self):
        rows=replay()
        self.assertEqual(rows["exact_cases"],10)
        self.assertGreater(rows["queries_each"],0)
        self.assertGreater(rows["reads_each"],0)
        self.assertEqual(rows["old_history_validations"],20)
        self.assertEqual(rows["new_history_validations"],10)

    def test_snapshot_requires_exact_keys_and_explicit_scope(self):
        from execution_workbench_cli import dispatch
        with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
            args,_,urls,_,bodies,_=_fixture(CASE_SPECS[0]);args,policy=args[:6],args[-1]
            s=Search(urls);r=Reader(bodies)
            expected=owner.start_literal_priority(*args,policy,directives=[],options=OPTIONS,search_reader=s,source_reader=r,
                search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
            env=dict(operation="literal_priority_round_snapshot",**dict(zip(KEYS,args)),policy=policy,directives=[],options=OPTIONS,
                search_snapshots={k:Search(urls).search({"phrase":k}) for k in s.calls},
                source_snapshots={k:bodies[k] for k in r.calls})
            self.assertEqual(dispatch(env),expected)
            with self.assertRaises(ValueError):dispatch(dict(env,search_snapshots={**env["search_snapshots"],"unrequested":[]}))
            with self.assertRaises(ValueError):dispatch(dict(env,options={k:v for k,v in OPTIONS.items() if k!="dispatch_scope"}))
            with self.assertRaises(ValueError):dispatch(dict(env,observations=[]))

    def test_exact_pending_priority_receipt_explicit_and_legacy_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from execution_workbench_cli import dispatch
        from execution_workbench_round import SearchReceiptPending
        from test_execution_workbench_general_receipt_cli import invoke,NO_PAGE,NO_SEARCH
        setup = """
import execution_workbench_queries as query_module
import execution_workbench_sources as source_module
from test_execution_workbench_literal_dispatch import Clock
query_module.datetime=Clock
source_module.datetime=Clock
"""
        with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
            for spec in CASE_SPECS:
                args,_,urls,_,bodies,_=_fixture(spec);a,policy=args[:6],args[-1]
                obs=extract_numeric_observations(*a)["observations"]
                for route in ("priority","literal_priority"):
                    with self.subTest(fixture=spec[0],route=route),TemporaryDirectory() as tmp:
                        se,rd=Search(urls),Reader(bodies)
                        method=owner.start_priority if route=="priority" else owner.start_literal_priority
                        suffix=(obs,policy) if route=="priority" else (policy,)
                        method(*a,*suffix,directives=[],options=OPTIONS,search_reader=se,source_reader=rd,
                            search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
                        self.assertTrue(se.calls);self.assertTrue(rd.calls)
                        env=dict(operation=route+"_round_snapshot",**dict(zip(KEYS,a)),policy=policy,directives=[],options=OPTIONS,
                            search_snapshots={k:Search(urls).search({"phrase":k}) for k in se.calls},
                            source_snapshots={k:bodies[k] for k in rd.calls})
                        if route=="priority":env["observations"]=obs
                        expected=dispatch(env)
                        broken=dict(env,source_snapshots={})
                        with self.assertRaises(SearchReceiptPending) as pending:
                            dispatch(broken)
                        root=Path(tmp)
                        before,pending_file=invoke(root,"pending",broken,setup=setup+NO_PAGE)
                        self.assertEqual(before.returncode,1,before.stderr)
                        captured=json.loads(pending_file.read_bytes())["capture"]
                        self.assertEqual(captured,pending.exception.capture)
                        receipt=captured["search_result"]
                        replay=dict(env,search_snapshots={},search_result=receipt)
                        # Native callable and CLI top-level recover the same
                        # complete output; previous competent nested import remains supported.
                        with patch.object(queries,"_read_search_capture",side_effect=AssertionError("repeat search")):
                            self.assertEqual(dispatch(replay),expected)
                            legacy=dict(env,search_snapshots={},options=dict(OPTIONS,search_result=receipt))
                            self.assertEqual(dispatch(legacy),expected)
                            imported=method(*a,*suffix,directives=[],options=OPTIONS,search_result=receipt,source_reader=Reader(bodies),
                                search_capture_origin="IMPORTED_EXPLICIT_SEARCH_SNAPSHOT",source_capture_origin="IMPORTED_EXPLICIT_SNAPSHOT")
                            self.assertEqual(imported,expected)
                        proc,out=invoke(root,"recovered",replay,setup=setup+NO_SEARCH)
                        self.assertEqual(proc.returncode,0,proc.stderr)
                        self.assertEqual(json.loads(out.read_bytes())["result"],expected)
                        self.assertEqual(out.stat().st_mode&0o777,0o600)
                        bad=(dict(replay,search_snapshots=env["search_snapshots"]),
                             dict(replay,options=dict(OPTIONS,search_result=receipt)),
                             dict(replay,search_result=None),
                             dict(replay,search_result=dict(receipt,search_fingerprint="0"*64)))
                        with patch.object(queries,"_read_search_capture",side_effect=AssertionError("unexpected search")), \
                             patch.object(sources.ExactRoundSnapshotReader,"read",side_effect=AssertionError("unexpected page")):
                            for invalid in bad:
                                with self.assertRaises(ValueError):dispatch(invalid)
                            with self.assertRaises(ValueError):
                                method(*a,*suffix,directives=[],options=OPTIONS,search_result=receipt,search_reader=Search(urls),source_reader=Reader(bodies))

    def test_capacity_holds_all_candidates_before_transport(self):
        req,ds=inputs();tid=ds[0]["task_id"];urls=[f"https://terms{i}.example/quoted" for i in range(7)]
        bodies={u:"; ".join(f"{i*80+j} USD per eligible unit per month" for j in range(80)) for i,u in enumerate(urls)}
        waves=[capture(req,[dict(ds[0],urls=[u])],{u:bodies[u]}) for u in urls]
        criteria=[dict(key="charge",question="Check stated charge",matched_basis="Same eligible unit and month",decision_consequence="Check cost ceiling")]
        mappings=[dict(criterion="charge",alternative="Owned",review_ids=[x["review_id"] for wave in waves for x in wave["collection"]["review_items"]],scope_match="MATCHED_CONTEXT")]
        args=(req,waves,tid,criteria,mappings,[dict(criterion="charge",basis=BASIS,baseline="Owned")])
        policy=dict(objective=req["scope"]["objective"],constraints=[dict(criterion="charge",basis=BASIS,operator="AT_MOST",threshold="10")])
        s=Search({});r=Reader({})
        with patch.object(owner,"_start",side_effect=AssertionError("capacity must not call dispatch")):
            got=owner.start_literal_priority(*args,policy,directives=[],options=OPTIONS,search_reader=s,source_reader=r)
        self.assertIsNone(got["dispatch"])
        self.assertEqual(got["literal_priority"]["extraction"]["all_literal_candidate_count"],560)
        self.assertEqual(got["literal_priority"]["status"],"OBSERVATION_CAPACITY_DEFERRED")
        self.assertEqual(s.calls,[]);self.assertEqual(r.calls,[])
        self.assertFalse(got["execution_authorized"])
        for supplied in ({"options":dict(OPTIONS,search_result={"forged":True})}, {"options":OPTIONS,"search_result":{"forged":True}}):
            with self.assertRaises(ValueError):
                owner.start_literal_priority(*args,policy,directives=[],**supplied)
        with self.assertRaises(ValueError):
            owner.start_literal_priority(*args,dict(policy,objective="Different objective"),directives=[],options=OPTIONS)
        with self.assertRaises(ValueError):
            owner.start_literal_priority(*args,policy,directives=None,options=OPTIONS)
        with self.assertRaises(ValueError):
            owner.start_literal_priority(*args,policy,directives=[],options=dict(OPTIONS,anchors=None))

    def test_unrelated_directive_and_wrong_scope_refuse_before_transport(self):
        args,policy=baseline(SCOPES[0]);args=args[:6]
        prepared=owner.prepare_literal_priority(*args,policy)["preparation"]
        other=next(t["task_id"] for t in prepared["workbench"]["next_tasks"] if t["lever"]=="buyer")
        s=Search({});r=Reader({})
        for directives,opts in [([dict(task_id=other,alternative=None,urls=["https://one.example/terms"])],OPTIONS),
                                 ([],dict(OPTIONS,dispatch_scope="GENERAL_WORKBENCH"))]:
            with self.assertRaises(ValueError):
                owner.start_literal_priority(*args,policy,directives=directives,options=opts,search_reader=s,source_reader=r)
        self.assertEqual(s.calls,[]);self.assertEqual(r.calls,[])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),sort_keys=True,indent=2))
    else:unittest.main()
