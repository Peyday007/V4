"""Synthetic excluded-lead partial captures; no automatic repeated query."""
import unittest
from copy import deepcopy

from execution_workbench import build
from execution_workbench_cli import dispatch
from execution_workbench_query_progress import start_query_progress
from execution_workbench_round import start, complete
from test_execution_workbench_incomplete_conflict import original,prepare,OPTS,Controlled
from test_execution_workbench_query_progress import notes

def excluded(family,mode,lever="buyer"):
    _,_,r,pair,tr=original(family,mode,lever=lever)
    out=complete(r,notes(r,label="OUT_OF_SCOPE"),recheck_by="2027-01-04T12:00:00Z")
    return dict(out["next_request"],as_of="2027-01-04T10:00:00Z"),out["waves"],r,pair,tr

class IncompleteExcludedTests(unittest.TestCase):
    def test_partial_excluded_leads_no_default_repeat_and_explicit_exact_refresh(self):
        for family,lever in (("Fixture rental","buyer"),("Fixture service","competitors"),("Fixture license","permissions")):
            for mode in ("invalid","overflow","error"):
                with self.subTest(family=family,mode=mode):
                    q,h,r,pair,tr=excluded(family,mode,lever)
                    before=deepcopy([q,h,r])
                    p=prepare(q,h,[r]);retry=prepare(q,h,[r],retry_failed_searches=True)
                    self.assertEqual(p["next_action"],"RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY")
                    hold=p["temporary_incomplete_excluded_query_holds"][0]
                    self.assertEqual({k:hold[k] for k in pair},pair)
                    self.assertEqual(hold["attempts"][0]["search_fingerprint"],r["search_result"]["search_fingerprint"])
                    self.assertEqual(p["round_preview"]["search_phrases"],[])
                    self.assertEqual(retry["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
                    self.assertEqual(retry["round_preview"]["search_phrases"],[r["query_plan"]["queries"][0]["phrase"]])
                    self.assertEqual(retry["explicit_search_refresh_query_ids"],[retry["round_preview"]["query_plan"]["queries"][0]["query_id"]])
                    self.assertEqual(retry,dispatch(dict(operation="prepare_query_progress",request=q,waves=h,prior_rounds=[r],options=dict(OPTS,retry_failed_searches=True))))
                    self.assertEqual([q,h,r],before)
                    self.assertEqual(len(tr.searches),1);self.assertEqual(len(tr.reads),1)
                    self.assertFalse(retry["execution_authorized"])

    def test_clean_exclusion_remains_and_fresh_receipt_then_clean_hold(self):
        q,h,r,pair,tr=excluded("Fixture clean","clean")
        for flag in (False,True):
            p=prepare(q,h,[r],retry_failed_searches=flag)
            self.assertEqual(p["next_action"],"SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH")
            self.assertEqual({k:p["temporary_excluded_query_holds"][0][k] for k in pair},pair)
            self.assertFalse(p.get("temporary_incomplete_excluded_query_holds"))
            self.assertFalse(p.get("explicit_search_refresh_query_ids"))
        q,h,r,pair,tr=excluded("Fixture partial","error")
        p=prepare(q,h,[r],retry_failed_searches=True)
        with self.assertRaisesRegex(ValueError,"distinct route invocation"):
            start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
                retry_failed_searches=True,search_result=r["search_result"],**OPTS)
        reader=Controlled("clean","new","https://fixture.example/independent-terms")
        second=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,source_reader=reader,**OPTS)
        self.assertEqual(reader.refreshes,tr.searches)
        reviewed=complete(second,notes(second,label="OUT_OF_SCOPE"),recheck_by="2027-01-04T12:00:00Z")
        q2=dict(reviewed["next_request"],as_of="2027-01-04T11:00:00Z");h2=reviewed["waves"]
        after=prepare(q2,h2,[r,second])
        self.assertEqual(after["next_action"],"SUPPLY_NEW_EXACT_QUERY_OR_SOURCE_OR_EXPLICIT_REFRESH")
        self.assertFalse(after.get("temporary_incomplete_excluded_query_holds"))
        self.assertFalse(after["execution_authorized"])
        defer=[dict(task_id=x["task_id"],alternative=alt) for x in build(q2)["next_tasks"]
              for alt in x["alternatives"] or [None] if dict(task_id=x["task_id"],alternative=alt)!=pair]
        class Cached(Controlled):
            def search_with_acquisition(self,q):
                hits,error,meta=super().search_with_acquisition(q)
                meta["mode"]="CACHE_REPLAY"
                return hits,error,meta
        for tr3,hold in ((Cached("error","original"),False),(Controlled("error","fourth"),True)):
            with self.subTest(new_acquisition=hold):
                third=start(q2,h2,[],anchors=r["query_plan"]["anchors"],defer_associations=defer,
                    lead_policy="BOUNDED_PRIORITY_COVERAGE",search_reader=tr3,source_reader=tr3,**OPTS)
                o=complete(third,notes(third,label="OUT_OF_SCOPE"),recheck_by="2027-01-04T12:00:00Z")
                now=dict(o["next_request"],as_of="2027-01-04T11:30:00Z")
                res=prepare(now,o["waves"],[r,second,third])
                self.assertEqual(bool(res.get("temporary_incomplete_excluded_query_holds")),hold)
                self.assertEqual(bool(res.get("temporary_excluded_query_holds")),not hold)

    def test_rejected_only_refresh_does_not_clear_incomplete_transport_hold(self):
        for fn,field in ((excluded,"temporary_incomplete_excluded_query_holds"),
                         (original,"temporary_incomplete_conflict_query_holds")):
            with self.subTest(route=field):
                q,h,r,pair,tr=fn("Fixture rejected retry","error")
                p=prepare(q,h,[r],retry_failed_searches=True)
                reader=Controlled("clean","new","https://127.0.0.1/sealed")
                second=start_query_progress(q,h,[r],expected_fingerprint=p["progress_fingerprint"],
                    retry_failed_searches=True,search_reader=reader,source_reader=reader,**OPTS)
                self.assertEqual(len(second["lead_routing"]["rejected_leads"]),1)
                self.assertEqual(reader.reads,[])
                now=dict(q,as_of="2027-01-04T11:00:00Z")
                after=prepare(now,h,[r,second])
                self.assertEqual(after["next_action"],"RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY")
                self.assertTrue(after[field])
                retry=prepare(now,h,[r,second],retry_failed_searches=True)
                self.assertEqual(retry["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
                self.assertEqual(len(retry["explicit_search_refresh_query_ids"]),1)
                self.assertFalse(retry["execution_authorized"])

if __name__=="__main__":unittest.main()
