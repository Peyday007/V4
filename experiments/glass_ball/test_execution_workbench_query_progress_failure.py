"""Controlled failed-source isolation; preserve original retry authority."""
import unittest
from execution_workbench_bounded_query_benchmark import CASES,fixture
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_query_progress import notes
from execution_workbench import build

BUDGETS=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
class Two:
    def __init__(self,fail=True):self.searches=[];self.reads=[];self.fail=fail
    def search(self,item):
        self.searches.append(item["phrase"]);return [dict(kind="web",url="https://fixture.example/"+item["phrase"].split()[-3])]
    def read(self,item,parse):
        self.reads.append(item["url"])
        if self.fail and item["url"].endswith("B1"):raise ValueError("controlled unavailable original")
        return "Controlled terms for "+item["url"]

def first(case):
    q,a,s=fixture(case);q["as_of"]="2027-01-04T09:00:00Z"
    opts=dict(max_queries=2,anchors=a,max_urls_per_association=1,max_unique_urls=2,defer_associations=s,
        query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=2)
    t=Two();r=start(q,[],[],**opts,search_reader=t,source_reader=t)
    out=complete(r,notes(r),recheck_by="2027-01-04T12:00:00Z")
    return dict(out["next_request"],as_of="2027-01-04T10:00:00Z"),out["waves"],r,opts,t

def replay(case):
    q,h,r,opts,t=first(case)
    p=prepare_query_progress(q,h,[r],**BUDGETS)
    assert p["next_action"]=="IMPORT_EXACT_SEARCH_RESULT" and p["next_round_options"] is None
    failed={(i["task_id"],i["alternative"]) for i in r["collection"]["missing_reads"]}
    assert {(x["task_id"],x["alternative"]) for x in p["temporary_prior_query_holds"]}==failed
    assert len(p["pending_prior_leads"])==3
    second=Two();rr=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],search_reader=second,source_reader=second,**BUDGETS)
    oracle={(x["task_id"],"A1") for x in build(q)["tasks"] if x.get("key","").startswith("check_") and "A1" in x["alternatives"]}
    assert {(i["task_id"],i["alternative"]) for i in rr["collection"]["review_items"]}==oracle
    assert len(rr["query_plan"]["queries"])==1 and len(second.searches)==1
    assert not any("B1" in x for x in second.searches+second.reads)
    held={(u["task_id"],u["alternative"]) for u in rr["unresolved"] if u["reason"]=="PRIOR_LEAD_BLOCKER_TEMPORARY_QUERY_HOLD"}
    assert held==failed
    assert not held&{(u["task_id"],u["alternative"]) for u in rr["unresolved"] if u["reason"]=="EXPLICIT_RESEARCH_DEFERRAL_RETAINED"}
    # Competent manual single-wave reference: explicitly route only unreviewed
    # unaffected A, hold prior failed B. Original G5 now preserves the
    # temporary status in the next round rather than a permanent caller hold.
    manual=Two()
    refopts=dict(opts,anchors=[a for a in opts["anchors"] if (a["task_id"],a["alternative"]) in oracle],
      defer_associations=opts["defer_associations"]+[dict(task_id=t,alternative=a) for t,a in sorted(failed)])
    # Never resubmit already covered C anchors; normal active context skips C.
    ref=start(q,h,[],**refopts,search_reader=manual,source_reader=manual)
    assert rr["query_plan"]["queries"]==ref["query_plan"]["queries"] and rr["directives"]==ref["directives"]
    assert second.searches==manual.searches and second.reads==manual.reads
    out=complete(rr,notes(rr),recheck_by="2027-01-04T12:00:00Z")
    q3=dict(out["next_request"],as_of="2027-01-04T11:00:00Z")
    from execution_workbench_retention import merge_context
    m=merge_context(q3,out["waves"])
    # A successful alternative must not clear the same task's failed B.
    still_pending={t["task_id"] for t in m["workbench"]["next_tasks"]}
    assert {t for t,a in failed}<=still_pending
    assert not m["execution_authorized"]
    more=prepare_query_progress(q3,out["waves"],[r,rr],**BUDGETS)
    assert more["next_action"]=="REVIEW_PRIOR_LEAD_BLOCKERS" and not more["round_preview"]["search_phrases"]
    retry=prepare_query_progress(q3,out["waves"],[r,rr],retry_failed=True,**BUDGETS)
    assert {(d["task_id"],d["alternative"]) for d in retry["continuation"]["continuation"]["directives"]}==failed
    assert retry["next_action"]!="IMPORT_EXACT_SEARCH_RESULT"
    return dict(fixture=case[0],prior_failed=len(failed),prior_reviewed=len(r["collection"]["review_items"]),
        new_queries=len(second.searches),new_reads=len(second.reads),unaffected_reviews=len(oracle),failed_retries=0,
        later_explicit_retry_associations=len(retry["continuation"]["continuation"]["directives"]),
        failed_prior_retained=len(more["pending_prior_leads"]),matches_manual=True)

class FailedProgressTests(unittest.TestCase):
    def test_four_blocked_cases_continue_unrelated_work(self):
        for c in CASES:
            with self.subTest(case=c[0]):self.assertEqual(replay(c)["unaffected_reviews"],4)
    def test_private_hold_not_available_as_public_option(self):
        q,h,r,opts,_=first(CASES[0])
        with self.assertRaises(TypeError):
            start(q,h,[],**opts,temporary_query_holds=[])
