"""Synthetic explicit READY rechecks: partial usable captures remain retryable."""
import hashlib
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_cli import dispatch
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from execution_workbench_round import start,complete,preview
from execution_workbench_queries import _provider_phrase_key
from test_execution_workbench import request
from test_execution_workbench_sources import A,B,Reader
from test_execution_workbench_round import notes
from test_execution_workbench_ready_search_retry import OPTIONS

CASES=(("Synthetic rental","buyer"),("Synthetic service","competitors"),("Synthetic license","permissions"))
class Capture:
    def __init__(self,phrase,mode,identity,acquisition_mode="ACQUIRED",url=A):
        self.phrase=phrase;self.mode=mode;self.identity=identity;self.acquisition_mode=acquisition_mode
        self.url=url;self.calls=[];self.refreshes=[]
    def search(self,q):raise AssertionError("acquisition route required")
    def search_with_acquisition(self,q):
        self.calls.append(q["phrase"])
        hit=dict(kind="web",url=self.url)
        value=([hit,None] if self.mode=="invalid" else [hit]*65 if self.mode=="overflow" else
               [] if self.mode=="empty" else [hit]) if q["phrase"]==self.phrase else []
        err="FIXTURE_PARTIAL" if self.mode=="error" and q["phrase"]==self.phrase else None
        return value,err,dict(id=hashlib.sha256((self.identity+q["phrase"]).encode()).hexdigest()[:32],
            mode=self.acquisition_mode,provider_key=dict(kind=q["kind"],phrase=_provider_phrase_key(q["phrase"])))
    def refresh_search_with_acquisition(self,q):
        self.refreshes.append(q["phrase"])
        return self.search_with_acquisition(q)

def ready_case(family,lever):
    req=request(family,"Fixture buyer","Fixture offer")
    req["focus"][lever]=dict(question="Fixture alternative conditions?",alternatives=["A1","B1"],decision="Fixture choose or hold")
    target=next(x for x in build(req)["next_tasks"] if x["lever"]==lever)
    selected=dict(task_id=target["task_id"],alternative="A1")
    first=start(req,[],[dict(selected,urls=[A]),dict(selected,alternative="B1",urls=[B])],
                **dict(OPTIONS,max_queries=0,anchors=[],max_unique_urls=2),source_reader=Reader({A:"Fixture support A",B:"Fixture support B"}))
    done=complete(first,notes(first),recheck_by="2027-01-04T12:00:00Z")
    return done["next_request"],done["waves"],selected

def origin(family,lever,mode):
    req,waves,pair=ready_case(family,lever)
    opts=dict(OPTIONS,anchors=[],recheck_associations=[pair])
    qp=preview(req,waves,[],**opts)["query_plan"]
    q=next(q for q in qp["queries"] if pair in [{k:a[k] for k in pair} for a in q["associations"]])
    tr=Capture(q["phrase"],mode,"original")
    r=start(req,waves,[],**opts,search_reader=tr)
    return req,waves,pair,q,r,tr

class IncompleteReadyTests(unittest.TestCase):
    def test_partial_reviewed_hit_remains_explicit_exact_retry_across_mechanisms(self):
        for family,lever in CASES:
            for mode in ("invalid","overflow","error"):
                with self.subTest(family=family,mode=mode):
                    req,waves,pair,q,r,tr=origin(family,lever,mode)
                    frozen=deepcopy([req,waves,r]);calls=len(tr.calls)
                    p=prepare_query_progress(req,waves,[r],**OPTIONS)
                    retry=prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
                    self.assertEqual(p["next_action"],"RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY")
                    holds=p["temporary_failed_search_query_holds"]
                    self.assertTrue(any({k:h[k] for k in pair}==pair and any(x["search_fingerprint"]==r["search_result"]["search_fingerprint"] for x in h["attempts"]) for h in holds))
                    self.assertEqual(p["round_preview"]["search_phrases"],[])
                    self.assertEqual(retry["round_preview"]["search_phrases"],[q["phrase"]])
                    self.assertEqual(retry["explicit_search_refresh_query_ids"],[q["query_id"]])
                    self.assertEqual(retry,dispatch(dict(operation="prepare_query_progress",request=req,waves=waves,prior_rounds=[r],options=dict(OPTIONS,retry_failed_searches=True))))
                    self.assertEqual([req,waves,r],frozen);self.assertEqual(len(tr.calls),calls)
                    self.assertFalse(retry["execution_authorized"])

    def test_clean_distinct_retry_clears_but_cached_or_rejected_result_does_not(self):
        req,waves,pair,q,r,_=origin(*CASES[0],"error")
        p=prepare_query_progress(req,waves,[r],retry_failed_searches=True,**OPTIONS)
        for mode,url,clears in (("clean",A,True),("empty",A,True),("clean","https://127.0.0.1/fixture",False),("error","https://127.0.0.1/fixture",False)):
            with self.subTest(mode=mode,url=url):
                tr=Capture(q["phrase"],mode,mode+url,url=url)
                second=start_query_progress(req,waves,[r],expected_fingerprint=p["progress_fingerprint"],
                    retry_failed_searches=True,search_reader=tr,**OPTIONS)
                self.assertEqual(tr.refreshes,[q["phrase"]])
                after=prepare_query_progress(req,waves,[r,second],retry_failed_searches=True,**OPTIONS)
                self.assertEqual(bool(after.get("explicit_search_refresh_query_ids")),not clears)
                if not clears:
                    hold=prepare_query_progress(req,waves,[r,second],**OPTIONS)["temporary_failed_search_query_holds"][0]
                    self.assertEqual(hold["observed_route_invocations"],2)
                    self.assertEqual({a["search_fingerprint"] for a in hold["attempts"]},
                                     {r["search_result"]["search_fingerprint"],second["search_result"]["search_fingerprint"]})
                    latest=next(a for a in hold["attempts"] if a["search_fingerprint"]==second["search_result"]["search_fingerprint"])
                    self.assertIn("REJECTED_LEADS",latest["outcomes"])
                    self.assertEqual(latest["rejected_lead_count"],1)
                    if mode=="error":self.assertIn("TRANSPORT_ERROR",latest["outcomes"])
        # A merely later cache replay cannot clear a partial original capture.
        cached=Capture(q["phrase"],"clean","cache",acquisition_mode="CACHE_REPLAY")
        second=start(req,waves,[],**dict(OPTIONS,anchors=[],recheck_associations=[pair]),search_reader=cached)
        after=prepare_query_progress(req,waves,[r,second],retry_failed_searches=True,**OPTIONS)
        self.assertEqual(after["explicit_search_refresh_query_ids"],[q["query_id"]])

if __name__=="__main__":unittest.main()
