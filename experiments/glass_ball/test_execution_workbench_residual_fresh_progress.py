"""Synthetic residual fresh-query/source scope selection, not a commercial test."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_round import start,preview
from execution_workbench_query_progress import prepare_query_progress,capture_query_progress_search,start_query_progress
from execution_workbench_continuation import plan_continuation
from execution_workbench_queries import search
from execution_intelligence import _fingerprint
from test_execution_workbench_complete_query_coverage import fixture,FixtureReader
from test_execution_workbench_complete_lead_coverage import FixtureHits,finish
from test_execution_workbench_sources import Reader
from test_execution_workbench_cache import later_wave

NEW="BOUNDED_PRIORITY_RESIDUAL_COMPLETE_TASK_COVERAGE"
OLD="BOUNDED_PRIORITY_COVERAGE"
CASES=(
 ("pairs","Synthetic access fixture",1,[("a","BLOCKING",["A1","A2"]),("b","BLOCKING",["A1","A2"]),
              ("c","BLOCKING",["H1","C2"]),("d","BLOCKING",["H1","D2"]),("e","BLOCKING",["H1","E2"])]),
 ("tiers","Synthetic records fixture",1,[("a","MATERIAL",["A1","A2"]),("b","MATERIAL",["A1","A2"]),
              ("c","MATERIAL",["H1","C2"]),("d","MATERIAL",["H1","D2"]),("e","MATERIAL",["H1","E2"]),
              ("f","LATER",["H1","F2"])]))

def setup(case):
    q,a,s,b=fixture(case)
    inc={alt:[alt] for _,_,alts in case[3] for alt in alts}
    first=start(q,[],[],max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=a,
        defer_associations=s,search_reader=FixtureHits(inc),source_reader=FixtureReader())
    h=finish(first)
    return h["next_request"],h["waves"],first,inc

def ready(done):return {t.get("key") for t in done["workbench"]["review_queue"] if t.get("key")}

def opts(n):return dict(max_queries=n,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)

class ResidualFreshProgressTests(unittest.TestCase):
    def test_actual_query_and_lead_residual_closure_each_budget(self):
        for case in CASES:
            q,waves,first,inc=setup(case)
            for budget in (1,36):
                for policy in (OLD,NEW):
                    options=dict(opts(budget),fresh_allocation_policy=policy)
                    p=prepare_query_progress(q,waves,[first],**options)
                    sr,rd=FixtureHits(inc),FixtureReader()
                    cp=capture_query_progress_search(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_reader=sr,**options)
                    calls=len(sr.calls)
                    r=start_query_progress(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],
                        search_result=cp["search_result"],source_reader=rd,**options)
                    self.assertEqual(len(sr.calls),calls)
                    self.assertEqual(len(rd.calls),1)
                    self.assertFalse(r["execution_authorized"])
                    self.assertEqual(ready(finish(r)),{"a","b"} if policy==NEW else set())
                    if policy==NEW:
                        self.assertEqual(p["round_preview"]["query_plan"]["query_allocation"]["retained_context_credited_association_count"],2)
                        self.assertEqual(r["lead_routing"]["allocation_metrics"]["complete_tasks_covered"],2)
                        plan_continuation(q,finish(r)["waves"],r,max_urls_per_association=1,max_unique_urls=1)

    def test_credits_require_exact_history_and_manifest_pin(self):
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=NEW)
        p=prepare_query_progress(q,waves,[first],**o)
        qp=p["round_preview"]["query_plan"]
        sr=FixtureHits(inc)
        with self.assertRaises(ValueError):search(q,qp,reader=sr)
        with self.assertRaises(ValueError):search(q,qp,reader=sr,prior_waves=[])
        forged=deepcopy(qp);forged["residual_context"]["credited_associations"]=[]
        forged["query_plan_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="query_plan_fingerprint"})
        with self.assertRaises(ValueError):search(q,forged,reader=sr,prior_waves=waves)
        legacy=prepare_query_progress(q,waves,[first],**opts(1))
        with self.assertRaises(ValueError):capture_query_progress_search(q,waves,[first],expected_fingerprint=legacy["progress_fingerprint"],search_reader=sr,**o)
        self.assertFalse(sr.calls)
        receipt=search(q,qp,reader=sr,prior_waves=waves)
        self.assertEqual(len(sr.calls),1)
        cp=capture_query_progress_search(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_result=receipt,**o)
        self.assertEqual(cp["round_preview"]["lead_routing"]["allocation_metrics"]["complete_tasks_covered"],2)

    def test_explicit_held_and_changed_context_not_credited(self):
        q,waves,first,inc=setup(CASES[0]);tasks={t.get("key"):t["task_id"] for t in build(q)["tasks"] if t.get("key")}
        legacy=prepare_query_progress(q,waves,[first],**opts(1))
        options=dict(legacy["next_round_options"],query_policy=NEW,lead_policy=NEW)
        hold=dict(task_id=tasks["a"],alternative="A1")
        p=preview(q,waves,[],**dict(options,defer_associations=options["defer_associations"]+[hold]))
        self.assertEqual(p["query_plan"]["query_allocation"]["retained_context_credited_association_count"],1)
        self.assertNotIn(hold,p["query_plan"]["residual_context"]["credited_associations"])
        for body in ("Different controlled version",None):
            from execution_workbench_sources import collect
            scope=dict(task_id=tasks["c"],alternative="C2",urls=["https://fixture.example/lead/A1"])
            c=collect(q,[scope],reader=Reader({scope["urls"][0]:body}))
            wave=later_wave(q,[scope],c,cutoff="2027-01-05T00:00:00Z")
            p=preview(q,waves+[wave],[],**options)
            self.assertEqual(p["query_plan"]["query_allocation"]["retained_context_credited_association_count"],0)

    def test_standalone_snapshot_cli_history_bound_and_anchor_suggestions(self):
        from execution_workbench_cli import dispatch
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=NEW)
        p=prepare_query_progress(q,waves,[first],**o);qp=p["round_preview"]["query_plan"]
        sr=FixtureHits(inc)
        snapshots={x["phrase"]:sr.search(x) for x in qp["queries"]}
        envelope=dict(operation="search_snapshot",request=q,query_plan=qp,snapshots=snapshots)
        with self.assertRaises(ValueError):dispatch(envelope)
        result=dispatch(dict(envelope,prior_waves=waves))
        route=dict(operation="route_leads_bounded_residual_coverage",request=q,query_plan=qp,
            search_result=result,max_urls_per_association=1,max_unique_urls=1,prior_waves=waves)
        self.assertEqual(dispatch(route)["allocation_metrics"]["complete_tasks_covered"],2)
        with self.assertRaises(ValueError):dispatch(dict(route,prior_waves=[]))
        for operation in ("suggest_query_anchors","suggest_query_anchor_components"):
            env=dict(operation=operation,request=q,query_plan=qp)
            with self.assertRaises(ValueError):dispatch(env)
            self.assertFalse(dispatch(dict(env,prior_waves=waves))["execution_authorized"])
        with self.assertRaisesRegex(ValueError,"history-bound round"):
            dispatch(dict(operation="apply_query_anchor_review",request=q,query_plan=qp,selections=[]))

    def test_explicit_ready_recheck_standalone_excludes_previous_exact_link(self):
        from test_execution_workbench_recheck_entrypoints import ready as ready_fixture,A,C
        from test_execution_workbench_round import OPTIONS
        from execution_workbench_queries import route_residual_coverage
        q,waves,recheck=ready_fixture()
        p=preview(q,waves,[],**dict(OPTIONS,max_queries=36,query_policy=NEW,lead_policy=NEW),recheck_associations=recheck)
        qp=p["query_plan"]
        target=(recheck[0]["task_id"],recheck[0]["alternative"])
        query=next(x for x in qp["queries"] if target in {(a["task_id"],a["alternative"]) for a in x["associations"]})
        class Search:
            def search(self,item):
                return [dict(kind="web",url=A),dict(kind="web",url=C)] if item["phrase"]==query["phrase"] else []
        sr=search(q,qp,reader=Search(),prior_waves=waves)
        route=route_residual_coverage(q,qp,sr,max_urls_per_association=1,max_unique_urls=1,prior_waves=waves)
        row=next(x for x in route["lead_routing"] if (x["task_id"],x["alternative"])==target)
        self.assertEqual(row["already_reviewed_urls"],[A])
        self.assertEqual(row["selected_urls"],[C])
        self.assertNotIn(recheck[0],qp["residual_context"]["credited_associations"])

    def test_zero_search_origin_still_checks_history_and_exclusions(self):
        from execution_workbench_continuation import _prior_leads
        q,waves,first,inc=setup(CASES[0])
        p=prepare_query_progress(q,waves,[first],**opts(1))
        o=dict(p["next_round_options"],query_policy=NEW,lead_policy=NEW)
        o["defer_associations"]=[dict(task_id=t["task_id"],alternative=a) for t in build(q)["next_tasks"] for a in t["alternatives"] or [None]]
        r=start(q,waves,[],**o)
        self.assertEqual(r["query_plan"]["queries"],[])
        self.assertIsNone(r["search_result"])
        _prior_leads(r)
        for mutate in ("credit","exclusion","history"):
            forged=deepcopy(r);qp=forged["query_plan"];rc=qp["residual_context"]
            if mutate=="credit":rc["credited_associations"]=[rc["excluded_associations"][0]]
            elif mutate=="exclusion":rc["excluded_associations"].pop()
            else:rc["history_fingerprint"]="0"*64
            qp["query_plan_fingerprint"]=_fingerprint({k:v for k,v in qp.items() if k!="query_plan_fingerprint"})
            forged["round_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="round_fingerprint"})
            with self.assertRaises(ValueError):_prior_leads(forged)


EXCHANGE="BOUNDED_PRIORITY_RESIDUAL_EXCHANGE_COMPLETE_TASK_COVERAGE"


class ResidualExchangeFreshTests(unittest.TestCase):
    def test_heldout_native_retained_credit_and_lead_exchange(self):
        import random
        from test_execution_workbench_complete_lead_coverage import fixture_with_leads,PREFIX
        from test_execution_workbench_complete_query_coverage import TIERS
        rng=random.Random(2399)
        for i in range(12):
            tasks={f"t{j:02}":dict(task_id=f"t{j:02}",alternatives=[f"A{j:02}_{k}" for k in range(rng.choice([2,2,3]))],
                priority="BLOCKING" if i%3 else rng.choices(TIERS,[6,3,1])[0]) for j in range(12)}
            pairs=[(t,a) for t,v in tasks.items() for a in v["alternatives"]]
            urls=[f"u{j:02}" for j in range(18+i%3)]
            vals=[rng.sample(urls,rng.choice([1,2,3,3])) for _ in pairs];budget=6+i%3
            if i not in (1,7,11):continue
            with self.subTest(i=i):
                inc={a:v for (t,a),v in zip(pairs,vals,strict=True)}
                inc.update({f"R{j:02}":["shared_retained"] for j in range(len(tasks))})
                data=[(t,v["priority"],v["alternatives"]+[f"R{j:02}"]) for j,(t,v) in enumerate(tasks.items())]
                scope={1:"Synthetic identity checks",7:"Synthetic lifecycle terms",11:"Synthetic delivery authentication"}[i]
                q,a,s,b,d=fixture_with_leads((f"residual-{i}",scope,budget,data,inc))
                first=finish(start(q,[],[r for r in d if r["alternative"].startswith("R")],
                    max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[],source_reader=FixtureReader()))
                a=[r for r in a if not r["alternative"].startswith("R")];results=[];contexts=[]
                class OrderedHits:
                    def __init__(self):self.calls=[]
                    def search(self,item):
                        self.calls.append(item["phrase"])
                        return [dict(kind="web",url=PREFIX+v) for token in item["phrase"].split() if token in inc for v in inc[token]]
                for policy in (NEW,EXCHANGE):
                    sr,rd=OrderedHits(),FixtureReader()
                    r=start(q,first["waves"],[],max_queries=36,max_urls_per_association=1,max_unique_urls=budget,
                        max_fresh_reads=budget,anchors=a,defer_associations=s,query_policy=policy,lead_policy=policy,
                        search_reader=sr,source_reader=rd)
                    contexts.append(r["query_plan"]["residual_context"])
                    self.assertEqual(len(contexts[-1]["credited_associations"]),12)
                    self.assertEqual(len(sr.calls),len(pairs));self.assertEqual(len(rd.calls),budget)
                    done=finish(r);results.append(sum(t in ready(done) and v["priority"]=="BLOCKING" for t,v in tasks.items()))
                    self.assertFalse(r["execution_authorized"]);self.assertEqual(r["lead_routing"]["allocation_policy"],policy)
                    plan_continuation(q,done["waves"],r,max_urls_per_association=1,max_unique_urls=budget)
                self.assertEqual(contexts[0],contexts[1])
                self.assertEqual(results,{1:[8,9],7:[9,10],11:[9,10]}[i])

    def test_exact_fresh_progress_and_history_gates(self):
        from execution_workbench_queries import plan,route_residual_coverage,apply_anchor_review
        from execution_workbench_continuation import _prior_leads
        from execution_workbench_cli import dispatch
        q,waves,first,inc=setup(CASES[0]);o=dict(opts(1),fresh_allocation_policy=EXCHANGE)
        p=prepare_query_progress(q,waves,[first],**o);old=prepare_query_progress(q,waves,[first],**dict(opts(1),fresh_allocation_policy=NEW))
        qp=p["round_preview"]["query_plan"]
        self.assertEqual(qp["residual_context"],old["round_preview"]["query_plan"]["residual_context"])
        self.assertEqual(qp["queries"],old["round_preview"]["query_plan"]["queries"])
        self.assertEqual(p["fresh_allocation_policy"],EXCHANGE)
        sr,rd=FixtureHits(inc),FixtureReader()
        with self.assertRaises(ValueError):plan(q,max_queries=1,query_policy=EXCHANGE)
        with self.assertRaises(ValueError):search(q,qp,reader=sr)
        with self.assertRaises(ValueError):search(q,qp,reader=sr,prior_waves=[])
        forged=deepcopy(qp);forged["residual_context"]["credited_associations"]=[]
        forged["query_plan_fingerprint"]=_fingerprint({k:v for k,v in forged.items() if k!="query_plan_fingerprint"})
        with self.assertRaises(ValueError):search(q,forged,reader=sr,prior_waves=waves)
        with self.assertRaises(ValueError):apply_anchor_review(q,qp,[])
        for a,b in ((EXCHANGE,NEW),(NEW,EXCHANGE),(EXCHANGE,OLD),(OLD,EXCHANGE)):
            with self.assertRaises(ValueError):preview(q,waves,[],**dict(p["next_round_options"],query_policy=a,lead_policy=b))
        self.assertFalse(sr.calls)
        cp=capture_query_progress_search(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_reader=sr,**o)
        self.assertEqual(len(sr.calls),1)
        r=start_query_progress(q,waves,[first],expected_fingerprint=p["progress_fingerprint"],search_result=cp["search_result"],source_reader=rd,**o)
        self.assertEqual(len(sr.calls),1);self.assertEqual(len(rd.calls),1)
        self.assertEqual(ready(finish(r)),{"a","b"});_prior_leads(r)
        route=dict(operation="route_leads_bounded_residual_coverage",request=q,query_plan=qp,
            search_result=cp["search_result"],max_urls_per_association=1,max_unique_urls=1,prior_waves=waves)
        self.assertEqual(dispatch(route)["allocation_policy"],EXCHANGE)
        with self.assertRaises(ValueError):dispatch(dict(route,prior_waves=[]))
        # All explicit exclusions remain absent from residual credit.
        hold=qp["residual_context"]["credited_associations"][0]
        po=p["next_round_options"];held=preview(q,waves,[],**dict(po,defer_associations=po["defer_associations"]+[hold]))
        self.assertNotIn(hold,held["query_plan"]["residual_context"]["credited_associations"])


if __name__=="__main__":unittest.main()
