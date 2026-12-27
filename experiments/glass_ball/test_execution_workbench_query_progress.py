"""Controlled end-to-end exact quote/replan and retained original reference."""
import unittest
from execution_workbench_bounded_query_benchmark import CASES,fixture
from execution_workbench_round import start,complete,preview
from execution_workbench import build

PAGE="https://fixture.example/shared-terms"
class Transport:
    def __init__(self,body="Controlled fixture text for independent review."):
        self.searches=[];self.reads=[];self.body=body
    def search(self,q):
        self.searches.append(q["phrase"]);return [dict(kind="web",url=PAGE)]
    def read(self,item,parse):
        self.reads.append(item["url"]);return self.body

def notes(r,which=None,label="SUPPORTS_CONTEXT"):
    c=r["collection"]
    return [dict(review_id=x["review_id"],quote=next(p["text"] for p in c["pages"] if p["url"]==x["url"]),
                 classification=label,claim="Controlled fixture context only",decision_effect="Keep other alternatives unresolved")
            for x in c["review_items"] if which is None or which(x)]

def first(case,partial=False):
    q,a,s=fixture(case)
    q["as_of"]="2027-01-04T09:00:00Z"
    opts=dict(max_queries=2,anchors=a,max_urls_per_association=1,max_unique_urls=1,defer_associations=s,
        query_policy="BOUNDED_PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)
    t=Transport();r=start(q,[],[],**opts,search_reader=t,source_reader=t)
    first_review=r["collection"]["review_items"][0]["review_id"]
    out=complete(r,notes(r,(lambda row:row["review_id"]!=first_review) if partial else None),recheck_by="2027-01-04T12:00:00Z")
    return dict(out["next_request"],as_of="2027-01-04T10:00:00Z"),out["waves"],r,opts,t

def run_progress(case):
    from execution_workbench_query_progress import prepare_query_progress
    q,history,r,opts,t=first(case)
    repeated=Transport()
    legacy=start(q,history,[],**opts,search_reader=repeated,source_reader=repeated)
    p=prepare_query_progress(q,history,[r],max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
    assert p["next_action"]=="IMPORT_EXACT_SEARCH_RESULT"
    advanced=Transport()
    rr=start(q,history,[],**p["next_round_options"],search_reader=advanced,source_reader=advanced)
    old={(i["task_id"],i["alternative"]) for i in r["collection"]["review_items"]}
    again={(i["task_id"],i["alternative"]) for i in legacy["collection"]["review_items"]}
    new={(i["task_id"],i["alternative"]) for i in rr["collection"]["review_items"]}
    # Manual indexed baseline: B/C first wave, A second. D explicitly
    # deferred, never inferred; the one shared exact page already retained.
    oracle={(x["task_id"],"A1") for x in build(q)["tasks"] if x.get("key","").startswith("check_") and "A1" in x["alternatives"]}
    assert new==oracle and not new&old and again==old
    # Competent manual baseline knows the explicit oracle and builds the exact
    # literal pending-anchor list; no redundant searches.
    manual=Transport()
    ref_opts=dict(opts,anchors=[a for a in opts["anchors"] if (a["task_id"],a["alternative"]) in oracle],
                  defer_associations=sorted(opts["defer_associations"],key=lambda a:(a["task_id"],str(a["alternative"]))))
    ref=start(q,history,[],**ref_opts,search_reader=manual,source_reader=manual)
    assert rr["query_plan"]==ref["query_plan"] and rr["directives"]==ref["directives"]
    assert advanced.searches==manual.searches and advanced.reads==manual.reads
    out=complete(rr,notes(rr),recheck_by="2027-01-04T12:00:00Z")
    ref_out=complete(ref,notes(ref),recheck_by="2027-01-04T12:00:00Z")
    assert [(x["task_id"],x["status"]) for x in out["findings"]]==[(x["task_id"],x["status"]) for x in ref_out["findings"]]
    assert {i["task_id"] for i in rr["collection"]["review_items"]}=={i["task_id"] for i in ref["collection"]["review_items"]}
    next_=prepare_query_progress(dict(out["next_request"],as_of="2027-01-04T11:00:00Z"),out["waves"],[r,rr],
        max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
    assert not next_["round_preview"]["search_phrases"]
    # Every scope question/alternative remains in the worksheet; no actual
    # consideration, qualification, independent review or action inferred.
    assert len(next_["round_preview"]["task_worksheet"])==25
    assert not next_["execution_authorized"] and not out["execution_authorized"]
    return dict(fixture=case[0],first_queries=len(t.searches),first_reads=len(t.reads),first_reviews=len(old),
        repeated_queries=len(repeated.searches),repeated_reads=len(repeated.reads),repeated_reviews=len(again),repeated_new=0,
        advanced_queries=len(advanced.searches),advanced_reads=len(advanced.reads),advanced_new_reviews=len(new),
        reference_new=len(oracle),reference_queries=len(manual.searches),reference_reads=len(manual.reads),
        retained_waves=len(out["waves"]),remaining_explicit=len(p["next_round_options"]["defer_associations"]),
        final_searches=len(next_["round_preview"]["search_phrases"]),actual_superiority_proven=False)

class QueryProgressTests(unittest.TestCase):
    def test_four_mechanisms(self):
        for case in CASES:
            with self.subTest(case=case[0]):
                r=run_progress(case)
                self.assertEqual(r["advanced_new_reviews"],4)
                self.assertEqual(r["advanced_queries"],1)
                self.assertEqual(r["advanced_reads"],0)
    def test_pending_context_and_expiry(self):
        from execution_workbench_query_progress import prepare_query_progress
        from execution_workbench_cli import dispatch
        q,history,r,opts,_=first(CASES[0],partial=True)
        settings=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
        p=prepare_query_progress(q,history,[r],**settings)
        self.assertEqual(p["next_action"],"START_EXACT_RETAINED_REVIEW_ROUND")
        self.assertEqual(p,dispatch(dict(operation="prepare_query_progress",request=q,waves=history,prior_rounds=[r],options=settings)))
        q,history,r,opts,_=first(CASES[0])
        q["as_of"]="2027-01-04T13:00:00Z"
        p=prepare_query_progress(q,history,[r],**settings)
        self.assertTrue(p["continuation"]["continuation"]["directives"])
        self.assertNotEqual(p["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
    def test_changed_body_and_explicit_retry_not_ignored(self):
        from execution_workbench_query_progress import prepare_query_progress
        q,h,r,opts,_=first(CASES[0])
        # Re-capture known shared URL under a different active association,
        # independently controlled capture without extending original expiry.
        direct=[dict(task_id=t["task_id"],alternative="A1",urls=[PAGE])
                for t in build(q)["tasks"] if t.get("key")=="check_0"]
        # A changed body is introduced by a deliberately fresh independent
        # original wave; it cannot be passed as a fake cached replacement.
        fresh=start(q,[],direct,max_queries=0,max_urls_per_association=1,max_unique_urls=1,
            anchors=[],source_reader=Transport("Different controlled body."))
        f=complete(fresh,notes(fresh,label="PARTIAL"),recheck_by="2027-01-04T12:00:00Z")
        combined=h+f["waves"]
        p=prepare_query_progress(q,combined,[r],max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
        self.assertEqual(p["temporarily_reused_anchors"],[])
        self.assertFalse(p["execution_authorized"])

    def test_stale_and_changed_tasks(self):
        from execution_workbench_query_progress import prepare_query_progress
        q,history,r,opts,_=first(CASES[0])
        settings=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,max_fresh_reads=1)
        with self.assertRaises(ValueError):prepare_query_progress(q,[],[r],**settings)
        q["supplemental"][0]["question"]="Changed question must be explicitly remapped"
        with self.assertRaises(ValueError):prepare_query_progress(q,history,[r],**settings)
