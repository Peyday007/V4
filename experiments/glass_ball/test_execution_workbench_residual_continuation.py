"""Explicit synthetic continuation: retained context buys scheduling, not proof."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_round import start,complete
from execution_workbench_continuation import plan_continuation,plan_multi_continuation,prepare_continuation_round,start_continuation_round,prepare_multi_continuation_round,start_multi_continuation_round
from execution_workbench_cli import dispatch
from test_execution_workbench_complete_lead_coverage import fixture_with_leads,FixtureHits,FixtureReader,finish,PREFIX

NEW="BOUNDED_PRIORITY_RESIDUAL_COMPLETE_TASK_COVERAGE"
OPTS=dict(max_urls_per_association=1,max_unique_urls=1)
ROWS=[("a","BLOCKING",["A1","A2"]),("b","BLOCKING",["B1","B2"]),
      ("c","BLOCKING",["C1","C2"]),("d","BLOCKING",["D1","D2"]),("e","BLOCKING",["E1","E2"])]
INC={"A1":["seed"],"B1":["seed"],"A2":["close"],"B2":["close"],
     "C1":["broad"],"D1":["broad"],"E1":["broad"],"C2":["c2"],"D2":["d2"],"E2":["e2"]}

def setup(*,held=(),direct=False):
    q,a,s,b,d=fixture_with_leads(("residual","Controlled residual scope",1,ROWS,INC),missing=())
    tasks={t["key"]:t["task_id"] for t in build(q)["next_tasks"] if t.get("key")}
    holds=[dict(task_id=tasks[k],alternative=x) for k,x in held]
    sr,rd=FixtureHits(INC),FixtureReader()
    first=start(q,[],d if direct else [],max_queries=0 if direct else 36,max_urls_per_association=1,max_unique_urls=1,
                anchors=a,defer_associations=s+holds,search_reader=sr,source_reader=rd)
    history=finish(first)
    return q,tasks,first,history,sr

def selected_urls(p):return {u for x in p["directives"] for u in x["urls"]}
def ready(done):return {t.get("key") for t in done["workbench"]["review_queue"] if t.get("key")}

class ResidualContinuationTests(unittest.TestCase):
    def test_exact_one_read_finishes_two_residual_scopes_instead_of_broad(self):
        for direct in (False,True):
            q,tasks,first,h,sr=setup(direct=direct);cur=h["next_request"]
            old=plan_continuation(cur,h["waves"],first,**OPTS)
            new=plan_continuation(cur,h["waves"],first,**OPTS,allocation_policy=NEW)
            self.assertEqual(selected_urls(old),{PREFIX+"broad"})
            self.assertEqual(selected_urls(new),{PREFIX+"close"})
            self.assertEqual(new["allocation_metrics"]["complete_tasks_covered"],2)
            self.assertEqual(set(new["allocation_metrics"]["complete_task_ids"]),{tasks["a"],tasks["b"]})
            self.assertEqual(new["allocation_metrics"]["retained_context_credited_association_count"],2)
            self.assertEqual(new["search_calls"],0)
            self.assertFalse(new["execution_authorized"])
            self.assertEqual(new,dispatch(dict(operation="plan_round_continuation",request=cur,waves=h["waves"],prior_round=first,options=dict(OPTS,allocation_policy=NEW))))
            manifest=prepare_continuation_round(cur,h["waves"],first,**OPTS,allocation_policy=NEW)
            reader=FixtureReader()
            with self.assertRaises(ValueError):start_continuation_round(cur,h["waves"],first,expected_fingerprint="wrong",source_reader=reader,**OPTS,allocation_policy=NEW)
            self.assertFalse(reader.calls)
            r=start_continuation_round(cur,h["waves"],first,expected_fingerprint=manifest["manifest_fingerprint"],source_reader=reader,**OPTS,allocation_policy=NEW)
            self.assertEqual(reader.calls,[PREFIX+"close"])
            self.assertEqual(ready(finish(r)),{"a","b"})
            self.assertEqual(len(sr.calls),0 if direct else 10)
            self.assertEqual(old,plan_continuation(cur,h["waves"],first,**OPTS))

    def test_expired_context_not_credited_and_holds_remain(self):
        q,tasks,first,h,_=setup()
        expired=dict(h["next_request"],as_of="2027-01-06T00:00:00Z")
        p=plan_continuation(expired,h["waves"],first,**OPTS,allocation_policy=NEW)
        self.assertEqual(p["allocation_metrics"]["retained_context_credited_association_count"],0)
        self.assertEqual(p["allocation_metrics"]["complete_tasks_covered"],0)
        q,tasks,first,h,_=setup(held=[("a","A2")],direct=True)
        p=plan_continuation(h["next_request"],h["waves"],first,**OPTS,allocation_policy=NEW)
        self.assertEqual(p["allocation_metrics"]["complete_tasks_covered"],1)
        self.assertEqual(p["allocation_metrics"]["complete_task_ids"],[tasks["b"]])
        self.assertIn("EXPLICIT_DEFERRAL_RETAINED",{x["status"] for x in p["leads"] if x["task_id"]==tasks["a"] and x["alternative"]=="A2"})
        resumed=plan_continuation(h["next_request"],h["waves"],first,**OPTS,allocation_policy=NEW,
                                  resume_associations=[dict(task_id=tasks["a"],alternative="A2")])
        self.assertEqual(resumed["allocation_metrics"]["complete_tasks_covered"],2)

    def test_changed_or_failed_shared_body_cannot_supply_context_credit(self):
        from execution_workbench_sources import collect
        from test_execution_workbench_sources import Reader
        from test_execution_workbench_cache import later_wave
        q,tasks,first,h,_=setup()
        cur=h["next_request"];scope=dict(task_id=tasks["c"],alternative="C2",urls=[PREFIX+"seed"])
        for body in ("Different controlled source version",None):
            new=collect(cur,[scope],reader=Reader({PREFIX+"seed":body}))
            wave=later_wave(cur,[scope],new,cutoff="2027-01-05T00:00:00Z")
            p=plan_continuation(cur,h["waves"]+[wave],first,**OPTS,allocation_policy=NEW)
            self.assertEqual(p["allocation_metrics"]["retained_context_credited_association_count"],0)
            self.assertEqual(p["allocation_metrics"]["complete_tasks_covered"],0)
            self.assertTrue(p.get("retained_review_plan"))
            self.assertFalse(p["execution_authorized"])

    def test_ready_subset_recheck_does_not_credit_prior_context(self):
        from test_execution_workbench_recheck_continuation import ready as prior_ready,result_for
        from test_execution_workbench_recheck_entrypoints import C
        from test_execution_workbench_sources import A,Reader
        req,waves,selected=prior_ready()
        origin,s=result_for(req,waves,selected,[A,C])
        options=dict(OPTS,max_fresh_reads=1,allocation_policy=NEW)
        p=plan_continuation(req,waves,origin,**options)
        self.assertEqual(p["directives"],[dict(selected[0],urls=[C])])
        self.assertEqual(p["allocation_metrics"]["complete_tasks_covered"],0)
        self.assertEqual(p["allocation_metrics"]["retained_context_credited_association_count"],0)
        manifest=prepare_continuation_round(req,waves,origin,**options)
        rd=Reader({C:"Exact new fixture body"})
        r=start_continuation_round(req,waves,origin,expected_fingerprint=manifest["manifest_fingerprint"],source_reader=rd,**options)
        self.assertEqual(rd.reads,[C])
        self.assertFalse(r["execution_authorized"])

    def test_multi_origin_bound_and_invalid_policy(self):
        q,tasks,first,h,sr=setup(direct=True);cur=h["next_request"]
        # Additional explicitly retained origin with no fresh reads.
        q2,a,s,b,d=fixture_with_leads(("residual","Controlled residual scope",1,ROWS,INC))
        extra=start(cur,h["waves"],[],max_queries=36,max_urls_per_association=1,max_unique_urls=1,
               anchors=a,defer_associations=s,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0,
               search_reader=FixtureHits(INC),source_reader=FixtureReader())
        if extra["collection"]:
            h=finish(extra);cur=h["next_request"]
        originals=[first,extra]
        plan=plan_multi_continuation(cur,h["waves"],originals,**OPTS,allocation_policy=NEW)
        self.assertEqual(selected_urls(plan),{PREFIX+"close"})
        self.assertEqual(plan["allocation_metrics"]["complete_tasks_covered"],2)
        self.assertEqual(len(plan["prior_round_fingerprints"]),2)
        self.assertTrue(any(len(x["sources"])==2 for x in plan["leads"] if x["url"]==PREFIX+"close"))
        manifest=prepare_multi_continuation_round(cur,h["waves"],originals,**OPTS,allocation_policy=NEW)
        reader=FixtureReader()
        r=start_multi_continuation_round(cur,h["waves"],originals,**OPTS,allocation_policy=NEW,
                  expected_fingerprint=manifest["manifest_fingerprint"],source_reader=reader)
        self.assertEqual(ready(finish(r)),{"a","b"})
        self.assertEqual(reader.calls,[PREFIX+"close"])
        with self.assertRaises(ValueError):plan_continuation(cur,h["waves"],first,**OPTS,allocation_policy="UNKNOWN")

EXCHANGE="BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE"

class ResidualExchangeContinuationTests(unittest.TestCase):
    def test_stored_lead_exchange_completes_more_blocking_without_search(self):
        import random
        from test_execution_workbench_complete_query_coverage import TIERS
        rng=random.Random(88152)
        for i in range(10):
            tasks={f"t{j:02}":dict(alternatives=[f"A{j:02}_{k}" for k in range(rng.choice([2,2,3]))],
                priority="BLOCKING" if i%3 else rng.choices(TIERS,[6,3,1])[0]) for j in range(12)}
            pairs=[(t,a) for t,v in tasks.items() for a in v["alternatives"]]
            urls=[f"u{j:02}" for j in range(19+i%3)]
            inc={a:rng.sample(urls,rng.choice([1,2,3,3])) for t,a in pairs}
            if i not in (2,3,9):continue
            with self.subTest(i=i):
                inc.update({f"R{j:02}":["retained"] for j in range(12)})
                data=[(t,v["priority"],v["alternatives"]+[f"R{j:02}"]) for j,(t,v) in enumerate(tasks.items())]
                scope={2:"Synthetic stored access records",3:"Synthetic retained pricing terms",9:"Synthetic stored delivery constraints"}[i]
                q,a,s,b,d=fixture_with_leads((f"prior-{i}",scope,6+i%3,data,inc))
                h=finish(start(q,[],[r for r in d if r["alternative"].startswith("R")],
                    max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],source_reader=FixtureReader()))
                cur=h["next_request"];waves=h["waves"];sr,rd=FixtureHits(inc),FixtureReader()
                origin=start(cur,waves,[],max_queries=36,max_urls_per_association=1,max_unique_urls=b,
                    anchors=[r for r in a if not r["alternative"].startswith("R")],defer_associations=s,
                    max_fresh_reads=0,lead_policy="BOUNDED_PRIORITY_COVERAGE",search_reader=sr,source_reader=rd)
                self.assertFalse(rd.calls);self.assertEqual(len(sr.calls),len(pairs))
                expected,plans,completed=[],[],[]
                for policy in (NEW,EXCHANGE):
                    opts=dict(max_urls_per_association=1,max_unique_urls=b,max_fresh_reads=b,allocation_policy=policy)
                    plan=plan_continuation(cur,waves,origin,**opts);plans.append(plan)
                    self.assertFalse(plan["execution_authorized"]);self.assertEqual(plan["search_calls"],0)
                    self.assertEqual(plan["allocation_metrics"]["retained_context_credited_association_count"],12)
                    self.assertEqual(plan["allocation_metrics"]["read_budget"]["fresh_urls"],b)
                    self.assertEqual(plan,dispatch(dict(operation="plan_round_continuation",request=cur,waves=waves,prior_round=origin,options=opts)))
                    manifest=prepare_continuation_round(cur,waves,origin,**opts);reader=FixtureReader()
                    if policy==EXCHANGE:
                        with self.assertRaises(ValueError):
                            start_continuation_round(cur,waves,origin,expected_fingerprint=expected[0],source_reader=reader,**opts)
                        self.assertFalse(reader.calls)
                    expected.append(manifest["manifest_fingerprint"])
                    r=start_continuation_round(cur,waves,origin,expected_fingerprint=expected[-1],source_reader=reader,**opts)
                    self.assertEqual(len(reader.calls),b);self.assertFalse(r["execution_authorized"])
                    self.assertEqual(len(sr.calls),len(pairs))
                    done=finish(r);completed.append(sum(t in ready(done) and v["priority"]=="BLOCKING" for t,v in tasks.items()))
                self.assertEqual(completed,{2:[9,10],3:[5,6],9:[7,9]}[i])
                self.assertEqual(plans[0]["allocation_metrics"]["retained_context_credited_associations"],
                                 plans[1]["allocation_metrics"]["retained_context_credited_associations"])
                self.assertEqual([{(r["task_id"],r["alternative"],r["url"]) for r in p["leads"]} for p in plans],
                                 [{(r["task_id"],r["alternative"],r["url"]) for r in plans[0]["leads"]}]*2)
                self.assertEqual(plans[0],plan_continuation(cur,waves,origin,max_urls_per_association=1,max_unique_urls=b,max_fresh_reads=b,allocation_policy=NEW))

    def test_exchange_original_hold_and_expired_credit(self):
        q,tasks,first,h,_=setup(held=[("a","A2")],direct=True);cur=h["next_request"];waves=h["waves"]
        p=plan_continuation(cur,waves,first,**OPTS,allocation_policy=EXCHANGE)
        old=plan_continuation(cur,waves,first,**OPTS,allocation_policy=NEW)
        self.assertEqual(p["directives"],old["directives"])
        self.assertEqual(p["allocation_metrics"],old["allocation_metrics"])
        self.assertIn("EXPLICIT_DEFERRAL_RETAINED",{r["status"] for r in p["leads"] if r["task_id"]==tasks["a"] and r["alternative"]=="A2"})
        resumed=plan_continuation(cur,waves,first,**OPTS,allocation_policy=EXCHANGE,
            resume_associations=[dict(task_id=tasks["a"],alternative="A2")])
        self.assertEqual(resumed["allocation_metrics"]["complete_tasks_covered"],2)
        expired=plan_continuation(dict(cur,as_of="2027-01-06T00:00:00Z"),waves,first,**OPTS,allocation_policy=EXCHANGE)
        self.assertEqual(expired["allocation_metrics"]["retained_context_credited_association_count"],0)

if __name__=="__main__":unittest.main()
