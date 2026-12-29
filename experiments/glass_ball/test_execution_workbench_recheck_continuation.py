"""Synthetic exact recheck continuation: no real sources or candidate research."""
import copy
import unittest
from execution_workbench_round import start, complete, preview
from execution_workbench_continuation import (
    plan_continuation, plan_multi_continuation, prepare_continuation_round,
    start_continuation_round, prepare_multi_continuation_round,
)
from test_execution_workbench_recheck_entrypoints import ready, C
from test_execution_workbench_sources import A, B, Reader
from test_execution_workbench_round import OPTIONS, notes

D="https://four.example/terms"
E="https://five.example/terms"
BUDGET=dict(max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)


def result_for(req,waves,selected,urls,fresh=0):
    opts=dict(OPTIONS,max_queries=36,lead_policy="BOUNDED_PRIORITY_COVERAGE",
        max_fresh_reads=fresh,recheck_associations=selected)
    p=preview(req,waves,[],**opts)
    target=(selected[0]["task_id"],selected[0]["alternative"])
    q=next(q for q in p["query_plan"]["queries"] if target in
           {(a["task_id"],a["alternative"]) for a in q["associations"]})
    class Search:
        def __init__(self):self.calls=[]
        def search(self,item):
            self.calls.append(item["phrase"])
            return [{"kind":"web","url":u} for u in urls] if item["phrase"]==q["phrase"] else []
    s=Search();r=start(req,waves,[],**opts,search_reader=s,
        source_reader=Reader({u:"Fixture body "+u for u in urls}))
    return r,s


def statuses(plan):
    return {r["url"]:r["status"] for r in plan["leads"]}


class ExplicitRecheckContinuation(unittest.TestCase):
    def test_budget_limited_ready_recheck_reads_one_new_link_then_stops(self):
        req,waves,selected=ready()
        origin,search=result_for(req,waves,selected,[A,C,D])
        self.assertIsNone(origin["collection"])
        original=copy.deepcopy(origin)
        p=plan_continuation(req,waves,origin,**BUDGET)
        self.assertEqual(p["directives"],[dict(selected[0],urls=[C])])
        self.assertEqual(statuses(p)[A],"BODY_ALREADY_REVIEWED")
        self.assertEqual(statuses(p)[D],"CONTINUATION_BUDGET_DEFERRED")
        self.assertEqual(p["search_calls"],0)
        self.assertEqual(origin,original)
        m=prepare_continuation_round(req,waves,origin,**BUDGET)
        reader=Reader({C:"Fresh exact fixture"})
        r=start_continuation_round(req,waves,origin,expected_fingerprint=m["manifest_fingerprint"],
                                   source_reader=reader,**BUDGET)
        self.assertEqual(reader.reads,[C])
        self.assertEqual(r["prior_waves"],waves)
        self.assertFalse(r["execution_authorized"])
        finished=complete(r,notes(r),recheck_by="2027-01-01T00:00:00Z")
        after=plan_continuation(finished["next_request"],finished["waves"],origin,**BUDGET)
        self.assertEqual(after["directives"],[])
        self.assertEqual(statuses(after)[C],"BODY_ALREADY_REVIEWED")
        self.assertEqual(statuses(after)[D],"ACTIVE_CONTEXT_PRESENT")
        self.assertEqual(len(search.calls),len(origin["query_plan"]["queries"]))

    def test_multi_origin_exact_recheck_does_not_reopen_other_ready_alternative(self):
        req,waves,selected=ready()
        origin,_=result_for(req,waves,selected,[A,C])
        other=dict(task_id=selected[0]["task_id"],alternative="Authorized brokerage",urls=[E])
        unrelated=start(req,waves,[other],**dict(OPTIONS,max_queries=0,lead_policy="BOUNDED_PRIORITY_COVERAGE",
            max_fresh_reads=0))
        p=plan_multi_continuation(req,waves,[origin,unrelated],**BUDGET)
        self.assertEqual(p["directives"],[dict(selected[0],urls=[C])])
        self.assertEqual(statuses(p)[E],"CURRENT_TASK_DEFERRED_OR_CHANGED")
        self.assertEqual(p["search_calls"],0)
        manifest=prepare_multi_continuation_round(req,waves,[origin,unrelated],**BUDGET)
        self.assertEqual(manifest["round_preview"]["fresh_source_urls"],[C])
        self.assertEqual(manifest["continuation"]["prior_round_fingerprints"],
                         [origin["round_fingerprint"],unrelated["round_fingerprint"]])
        # An independent explicit deferral controls the original scope too.
        held=start(req,waves,[dict(selected[0],urls=[C])],**dict(OPTIONS,max_queries=0),
                   defer_associations=selected)
        blocked=plan_multi_continuation(req,waves,[origin,held],**BUDGET)
        self.assertFalse(blocked["directives"])
        self.assertEqual(statuses(blocked)[C],"EXPLICIT_DEFERRAL_RETAINED")
        resumed=plan_multi_continuation(req,waves,[origin,held],**BUDGET,
            resume_origins=[dict(selected[0],origin_round_fingerprint=held["round_fingerprint"])])
        self.assertEqual(resumed["directives"],[dict(selected[0],urls=[C])])

    def test_fresh_explicit_origin_after_prior_supported_recheck_is_not_suppressed(self):
        req,waves,selected=ready()
        origin,_=result_for(req,waves,selected,[A,C,D],fresh=1)
        done=complete(origin,notes(origin),recheck_by="2027-01-01T00:00:00Z")
        current=done["next_request"];history=done["waves"]
        second,_=result_for(current,history,selected,[A,C,E])
        p=plan_multi_continuation(current,history,[origin,second],**BUDGET)
        self.assertEqual(p["directives"],[dict(selected[0],urls=[E])])
        self.assertEqual(statuses(p)[C],"BODY_ALREADY_REVIEWED")
        self.assertEqual(statuses(p)[D],"ACTIVE_CONTEXT_PRESENT")
        self.assertEqual(statuses(p)[E],"SELECTED_FOR_NEXT_REVIEW_WAVE")

    def test_failed_recheck_attempt_remains_explicit_retry_and_no_loss_of_other_leads(self):
        req,waves,selected=ready();origin,_=result_for(req,waves,selected,[A,C])
        m=prepare_continuation_round(req,waves,origin,**BUDGET)
        reader=Reader({C:None})
        failed=start_continuation_round(req,waves,origin,expected_fingerprint=m["manifest_fingerprint"],
            source_reader=reader,**BUDGET)
        self.assertEqual(reader.reads,[C])
        done=complete(failed,[],recheck_by="2027-01-01T00:00:00Z")
        p=plan_continuation(done["next_request"],done["waves"],origin,**BUDGET)
        self.assertFalse(p["directives"])
        self.assertEqual(statuses(p)[C],"FAILED_READ_EXPLICIT_RETRY_REQUIRED")
        retry=plan_continuation(done["next_request"],done["waves"],origin,**BUDGET,retry_failed=True)
        self.assertEqual(retry["directives"],[dict(selected[0],urls=[C])])
        self.assertEqual(retry["search_calls"],0)

    def test_duplicate_or_expired_pre_origin_review_cannot_complete_new_recheck(self):
        req,waves,selected=ready()
        old,_=result_for(req,waves,selected,[A,C],fresh=1)
        done=complete(old,notes(old),recheck_by="2026-12-26T00:00:00Z")
        current=dict(done["next_request"],as_of="2026-12-27T00:00:00Z")
        origin,_=result_for(current,done["waves"],selected,[A,C,D])
        # Expired C is again a novel exact lead; copied earlier review after
        # the prefix is not a new review or source capture.
        history=done["waves"]+[done["waves"][-1]]
        p=plan_continuation(current,history,origin,**BUDGET)
        self.assertEqual(p["directives"],[dict(selected[0],urls=[C])])
        self.assertEqual(statuses(p)[D],"CONTINUATION_BUDGET_DEFERRED")

    def test_neutral_recheck_review_does_not_make_unread_novel_link_disappear(self):
        req,waves,selected=ready()
        origin,_=result_for(req,waves,selected,[A,C,D],fresh=1)
        neutral=[dict(n,classification="OUT_OF_SCOPE") for n in notes(origin)]
        done=complete(origin,neutral,recheck_by="2027-01-01T00:00:00Z")
        p=plan_continuation(done["next_request"],done["waves"],origin,**BUDGET)
        self.assertEqual(statuses(p)[C],"BODY_ALREADY_REVIEWED")
        self.assertEqual(p["directives"],[dict(selected[0],urls=[D])])

    def test_late_import_of_pre_search_support_is_not_new_recheck_completion(self):
        req,waves,selected=ready()
        earlier,_=result_for(req,waves,selected,[A,C],fresh=1)
        done=complete(earlier,notes(earlier),recheck_by="2027-01-01T00:00:00Z")
        # New query deliberately has the original prefix; earlier supporting
        # wave is supplied only after this query. Equal as_of does not imply
        # a later source capture or review of the requested new search.
        origin,_=result_for(req,waves,selected,[A,C,D])
        self.assertLess(earlier["collection"]["captured_at"],origin["search_result"]["captured_at"])
        p=plan_continuation(done["next_request"],done["waves"],origin,**BUDGET)
        self.assertEqual(statuses(p)[C],"BODY_ALREADY_REVIEWED")
        self.assertEqual(p["directives"],[dict(selected[0],urls=[D])])
