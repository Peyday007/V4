"""Synthetic continuation paths; no live research or recommendations."""
import copy
import unittest
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_round import OPTIONS,notes
from execution_workbench_round import start,complete,start_retained_review_round
from execution_intelligence import _fingerprint

C="https://three.example/terms"
D="https://four.example/terms"


class SearchRows:
    def __init__(self,rows):self.rows=iter(rows);self.calls=[]
    def search(self,item):
        self.calls.append(item);return [{"kind":"web","url":u} for u in next(self.rows)]


class ContinuationTests(unittest.TestCase):
    def test_carries_unread_search_leads_without_search_and_retries_failed_only_explicitly(self):
        from execution_workbench_continuation import plan_continuation
        from execution_workbench_cli import dispatch
        req,_=inputs()
        reader=SearchRows([[A],[B,C],[D]])
        first=start(req,[],[],**dict(OPTIONS,max_unique_urls=1),search_reader=reader,source_reader=Reader({A:None}))
        done=complete(first,[],recheck_by="2027-01-01T00:00:00Z")
        current,waves=done["next_request"],done["waves"]
        opts=dict(max_urls_per_association=1,max_unique_urls=3)
        plan=plan_continuation(current,waves,first,**opts)
        self.assertEqual({u for d in plan["directives"] for u in d["urls"]},{B,D})
        self.assertEqual(plan["next_round_options"]["max_queries"],0)
        self.assertTrue(any(x["url"]==A and x["status"]=="FAILED_READ_EXPLICIT_RETRY_REQUIRED" for x in plan["leads"]))
        self.assertTrue(any(x["url"]==C and x["status"]=="CONTINUATION_BUDGET_DEFERRED" for x in plan["leads"]))
        retry=plan_continuation(current,waves,first,**opts,retry_failed=True)
        self.assertEqual({u for d in retry["directives"] for u in d["urls"]},{A,B,D})
        self.assertEqual(dispatch(dict(operation="plan_round_continuation",request=current,waves=waves,
            prior_round=first,options=opts)),plan)
        second=start(current,waves,plan["directives"],**plan["next_round_options"],
                     source_reader=Reader({B:"Fixture B",D:"Fixture D"}),search_reader=reader)
        self.assertEqual(len(reader.calls),3)
        done2=complete(second,[],recheck_by="2027-01-01T00:00:00Z")
        again=plan_continuation(done2["next_request"],done2["waves"],first,**opts)
        self.assertEqual(again["directives"],[])
        self.assertTrue(any(x["url"]==C and x["status"]=="DEFERRED_PENDING_EXACT_RETAINED_REVIEW" for x in again["leads"]))
        self.assertTrue(any(x["url"]==B and x["status"]=="BODY_CAPTURED_REVIEW_REQUIRED" for x in again["leads"]))
        sheet=again["retained_review_plan"]
        retained=start_retained_review_round(done2["next_request"],done2["waves"],sheet,sheet["batches"][0]["batch_fingerprint"])
        partial=complete(retained,[dict(n,classification="PARTIAL") for n in notes(retained)])
        replan=plan_continuation(partial["next_request"],partial["waves"],first,**opts)
        self.assertEqual({u for d in replan["directives"] for u in d["urls"]},{C})
        self.assertFalse(again["execution_authorized"])
        with self.assertRaises(ValueError):plan_continuation(current,[],first,**opts)
        changed=copy.deepcopy(current);changed["scope"]["business"]="Changed scope"
        with self.assertRaises(ValueError):plan_continuation(changed,waves,first,**opts)
        bad=copy.deepcopy(first);bad["lead_routing"]["lead_routing"][0]["remaining_urls"]=[B]
        with self.assertRaises(ValueError):plan_continuation(current,waves,bad,**opts)
        bad["round_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="round_fingerprint"})
        with self.assertRaises(ValueError):plan_continuation(current,waves,bad,**opts)

    def test_direct_deferrals_and_reviewed_context_retained_until_explicit_resume(self):
        from execution_workbench_continuation import plan_continuation
        req,ds=inputs()
        direct=[dict(ds[0],urls=[A,C]),ds[1],dict(ds[2],urls=[D])]
        defer={k:ds[2][k] for k in ("task_id","alternative")}
        first=start(req,[],direct,**dict(OPTIONS,max_unique_urls=1,defer_associations=[defer]),
                    source_reader=Reader({A:"Fixture A"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        opts=dict(max_urls_per_association=1,max_unique_urls=3)
        current,waves=done["next_request"],done["waves"]
        plan=plan_continuation(current,waves,first,**opts)
        self.assertEqual(plan["directives"],ds[1:2])
        self.assertTrue(any(x["url"]==D and x["status"]=="EXPLICIT_DEFERRAL_RETAINED" for x in plan["leads"]))
        self.assertTrue(any(x["url"]==C and x["status"]=="ACTIVE_CONTEXT_PRESENT" for x in plan["leads"]))
        resumed=plan_continuation(current,waves,first,**opts,resume_associations=[defer])
        self.assertEqual({u for d in resumed["directives"] for u in d["urls"]},{B,D})
        with self.assertRaises(ValueError):plan_continuation(current,waves,first,**opts,resume_associations=[defer,defer])

    def test_later_failed_or_changed_reviewed_lead_is_not_suppressed(self):
        from execution_workbench_continuation import plan_continuation
        from test_execution_workbench_simultaneous import wave
        req,ds=inputs();d=ds[2];opts=dict(max_urls_per_association=1,max_unique_urls=2)
        first=start(req,[],[d],**OPTIONS,source_reader=Reader({A:"Original fixture"}))
        done=complete(first,notes(first),recheck_by="2027-01-01T00:00:00Z")
        q=dict(done["next_request"],as_of="2026-12-26T00:00:00Z")
        missing=wave(q,d,None,stamp="2026-12-26T01:00:00Z")
        plan=plan_continuation(q,done["waves"]+[missing],first,**opts)
        self.assertEqual(plan["leads"][0]["status"],"FAILED_READ_EXPLICIT_RETRY_REQUIRED")
        retry=plan_continuation(q,done["waves"]+[missing],first,**opts,retry_failed=True)
        self.assertEqual(retry["directives"],[d])
        changed=wave(q,ds[0],"New fixture",stamp="2026-12-26T01:00:00Z")
        plan=plan_continuation(q,done["waves"]+[changed],first,**opts)
        self.assertEqual(plan["leads"][0]["status"],"BODY_CAPTURED_REVIEW_REQUIRED")
        self.assertTrue(plan["leads"][0]["pending_observations"])
        self.assertFalse(plan["directives"])

    def test_zero_read_round_retains_all_returned_leads_and_bounded_replay(self):
        from execution_workbench_continuation import plan_continuation
        req,_=inputs()
        many=[f"https://fixture.example/{i}" for i in range(12)]
        reader=SearchRows([many,[B],[D]])
        first=start(req,[],[],**dict(OPTIONS,max_unique_urls=3,lead_policy="BOUNDED_PRIORITY_COVERAGE",
                    max_fresh_reads=0),search_reader=reader,source_reader=Reader({}))
        self.assertIsNone(first["collection"])
        self.assertEqual(first["directives"],[])
        plan=plan_continuation(req,[],first,max_urls_per_association=4,max_unique_urls=3,max_fresh_reads=2)
        self.assertEqual(len(plan["leads"]),14)
        self.assertEqual(plan["allocation_metrics"]["read_budget"]["fresh_urls"],2)
        self.assertEqual(plan["next_round_options"]["max_queries"],0)
        sources={u:"Synthetic body" for d in plan["directives"] for u in d["urls"]}
        next_round=start(req,[],plan["directives"],**plan["next_round_options"],source_reader=Reader(sources))
        self.assertEqual(next_round["collection"]["metrics"]["unique_reads"],2)
        self.assertEqual(len(reader.calls),3)
        # A changed question is not automatically mapped to the old lead.
        changed=copy.deepcopy(req)
        changed["focus"]["buyer"]={"question":"Different buyer decision","alternatives":["Fixture A","Fixture B"],"decision":"Independent new fixture question"}
        current=plan_continuation(changed,[],first,max_urls_per_association=4,max_unique_urls=3)
        self.assertTrue(all(r["status"]=="CURRENT_TASK_DEFERRED_OR_CHANGED" for r in current["leads"] if r["url"] in many))
