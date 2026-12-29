"""Controlled, exact search failures on already reviewed associations."""
import unittest
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from execution_workbench_round import start,preview,complete
from execution_workbench_queries import _provider_phrase_key
from test_execution_workbench_recheck_entrypoints import ready,C,keys
from test_execution_workbench_search_acquisition import REJECTED,OPTS
from test_execution_workbench_sources import A,Reader
from test_execution_workbench_round import notes

OPTIONS=dict(OPTS,max_queries=36)

class Search:
    def __init__(self,phrase,first,second=None):
        self.phrase=phrase;self.first=first;self.second=second;self.calls=[];self.refreshes=[];self.n=0
    def search(self,item):raise AssertionError("acquisition route required")
    def _call(self,item,value):
        self.n+=1
        if isinstance(value,Exception):raise value
        return value,None,dict(id=f"{self.n:032x}",mode="ACQUIRED",
            provider_key=dict(kind=item["kind"],phrase=_provider_phrase_key(item["phrase"])))
    def search_with_acquisition(self,item):
        self.calls.append(item["phrase"])
        return self._call(item,self.first if item["phrase"]==self.phrase else [])
    def refresh_search_with_acquisition(self,item):
        self.refreshes.append(item["phrase"])
        return self._call(item,self.second)

def origin(first,second=None):
    req,waves,selected=ready()
    opts=dict(OPTIONS,anchors=[],recheck_associations=selected)
    qp=preview(req,waves,[],**opts)["query_plan"]
    q=next(q for q in qp["queries"] if any(a["task_id"]==selected[0]["task_id"] and
        a["alternative"]==selected[0]["alternative"] for a in q["associations"]))
    reader=Search(q["phrase"],first,second)
    r=start(req,waves,[],**opts,search_reader=reader)
    return req,waves,selected,q,r,reader

class ReviewedReadySearchRetry(unittest.TestCase):
    def test_rejected_ready_recheck_exact_explicit_refresh_and_success_stops(self):
        req,waves,selected,q,r,reader=origin([REJECTED],[{"kind":"web","url":A},{"kind":"web","url":C}])
        p=prepare_query_progress(req,waves,[r],**OPTIONS)
        self.assertEqual(p["next_action"],"RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY")
        self.assertEqual(p["round_preview"]["search_phrases"],[])
        holds=p["temporary_failed_search_query_holds"]
        self.assertEqual([(h["task_id"],h["alternative"]) for h in holds],
                         [(selected[0]["task_id"],selected[0]["alternative"])])
        self.assertEqual(holds[0]["attempts"][0]["outcomes"],["REJECTED_LEADS"])
        retry=prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
        self.assertEqual(retry["explicit_search_refresh_query_ids"],[q["query_id"]])
        self.assertEqual(retry["round_preview"]["search_phrases"],[q["phrase"]])
        self.assertEqual(keys(retry["round_preview"]["query_plan"]),
                         {(selected[0]["task_id"],selected[0]["alternative"])})
        page=Reader({C:"Exact fixture body"})
        actual=start_query_progress(req,waves,[r],expected_fingerprint=retry["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,source_reader=page,**OPTIONS)
        self.assertEqual(reader.refreshes,[q["phrase"]])
        self.assertEqual(len(reader.calls),len(r["query_plan"]["queries"]))
        self.assertEqual(page.reads,[C])
        self.assertFalse(actual["execution_authorized"])
        done=complete(actual,notes(actual),recheck_by="2027-01-01T00:00:00Z")
        after=prepare_query_progress(done["next_request"],done["waves"],[r,actual],
            retry_failed_searches=True,**OPTIONS)
        self.assertNotIn("explicit_search_refresh_query_ids",after)
        self.assertNotIn(q["phrase"],after["round_preview"]["search_phrases"])

    def test_untagged_transport_error_is_explicit_retry_not_silent_skip(self):
        req,waves,selected,q,r,reader=origin(OSError("fixture failure"),[])
        self.assertNotIn("acquisition",next(x for x in r["search_result"]["queries"] if x["query_id"]==q["query_id"]))
        p=prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
        self.assertEqual(p["explicit_search_refresh_query_ids"],[q["query_id"]])
        actual=start_query_progress(req,waves,[r],expected_fingerprint=p["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,**OPTIONS)
        self.assertEqual(reader.refreshes,[q["phrase"]])
        self.assertEqual(actual["search_result"]["queries"][0]["hits"],[])
        after=prepare_query_progress(req,waves,[r,actual],retry_failed_searches=True,**OPTIONS)
        self.assertNotIn("explicit_search_refresh_query_ids",after)
        self.assertNotIn(q["phrase"],after["round_preview"]["search_phrases"])

    def test_clean_empty_ready_recheck_is_not_mislabeled_as_failed(self):
        req,waves,selected,q,r,reader=origin([],[])
        p=prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
        self.assertNotIn("explicit_search_refresh_query_ids",p)
        self.assertNotIn(q["phrase"],p["round_preview"]["search_phrases"])

    def test_explicit_deferral_retains_ready_association_without_refresh(self):
        req,waves,selected,q,r,reader=origin([REJECTED],[])
        held=start(req,waves,[dict(selected[0],urls=[C])],**dict(OPTIONS,max_queries=0,anchors=[]),
                   defer_associations=selected)
        p=prepare_query_progress(req,waves,[r,held],retry_failed_searches=True,**OPTIONS)
        self.assertNotIn("explicit_search_refresh_query_ids",p)
        self.assertNotIn(q["phrase"],p["round_preview"]["search_phrases"])

    def test_latest_capture_not_list_order_and_new_recheck_after_success(self):
        req,waves,selected,q,failed,reader=origin([REJECTED],[])
        p=prepare_query_progress(req,waves,[failed],retry_failed_searches=True,**OPTIONS)
        empty=start_query_progress(req,waves,[failed],expected_fingerprint=p["progress_fingerprint"],
            retry_failed_searches=True,search_reader=reader,**OPTIONS)
        for historical in ([failed,empty],[empty,failed]):
            result=prepare_query_progress(req,waves,historical,retry_failed_searches=True,**OPTIONS)
            self.assertNotIn("explicit_search_refresh_query_ids",result)
        new=start(req,waves,[],**dict(OPTIONS,anchors=[],recheck_associations=selected),search_reader=reader)
        for historical in ([failed,empty,new],[new,failed,empty]):
            result=prepare_query_progress(req,waves,historical,retry_failed_searches=True,**OPTIONS)
            self.assertEqual(result["explicit_search_refresh_query_ids"],[q["query_id"]])
            self.assertEqual(result["round_preview"]["search_phrases"],[q["phrase"]])

    def test_old_pending_explicit_query_is_not_a_ready_recheck_after_review(self):
        from test_execution_workbench_sources import inputs
        req,_=inputs()
        current,waves,selected=ready()
        opts=dict(OPTIONS,anchors=[],recheck_associations=selected)
        qp=preview(req,[],[],**opts)["query_plan"]
        q=next(q for q in qp["queries"] if any(a["task_id"]==selected[0]["task_id"] and
            a["alternative"]==selected[0]["alternative"] for a in q["associations"]))
        reader=Search(q["phrase"],[REJECTED],[])
        failed=start(req,[],[],**opts,search_reader=reader)
        p=prepare_query_progress(current,waves,[failed],retry_failed_searches=True,**OPTIONS)
        self.assertNotIn(q["query_id"],p.get("explicit_search_refresh_query_ids",[]))
        self.assertNotIn(q["phrase"],p["round_preview"]["search_phrases"])
