"""Exact pending query acquisition collisions: synthetic local controls only."""
import unittest
from copy import deepcopy
from execution_workbench_queries import _provider_phrase_key
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from execution_workbench_round import start,complete
from test_execution_workbench import request
from test_execution_workbench_sources import A,Reader
from test_execution_workbench_search_acquisition import OPTS,REJECTED

class Capture:
    def __init__(self,identity,mode="ACQUIRED",value=None,error=None):
        self.identity=identity;self.mode=mode;self.value=[] if value is None else value;self.error=error
        self.calls=[];self.refreshes=[]
    def search(self,q):raise AssertionError("explicit acquisition expected")
    def search_with_acquisition(self,q):
        self.calls.append(q["phrase"])
        return self.value,self.error,dict(id=self.identity,mode=self.mode,
            provider_key=dict(kind=q["kind"],phrase=_provider_phrase_key(q["phrase"])))
    def refresh_search_with_acquisition(self,q):
        self.refreshes.append(q["phrase"])
        return self.search_with_acquisition(q)

CASES=("Synthetic rental","Synthetic reimbursement processing","Synthetic licensing service")
CONFLICT="CONFLICTING_ACQUISITION_REQUIRES_EXPLICIT_REFRESH"
def context(name):
    req=request(name,"Fixture buyer","Fixture offer")
    return req,lambda reader,opts=OPTS:start(req,[],[],anchors=[],search_reader=reader,**opts),lambda history,retry=False:prepare_query_progress(req,[],history,retry_failed_searches=retry,**OPTS)

class PendingAcquisitionConflictTests(unittest.TestCase):
    def test_conflicting_no_lead_identity_stops_automatic_repeat_and_binds_explicit(self):
        for name in CASES:
            for first,second in ((Capture("a"*32,value=[REJECTED]),Capture("a"*32,value=[{**REJECTED,"url":"https://unsafe.local/other"}])),
                (Capture("a"*32,error="FIXTURE_ERROR"),Capture("a"*32)),
                (Capture("a"*32),Capture("a"*32,value=[REJECTED]))):
                with self.subTest(name=name,first=first.error or len(first.value),second=second.error or len(second.value)):
                    req,capture,state=context(name)
                    r,s=capture(first),capture(second)
                    q=r["query_plan"]["queries"][0]
                    frozen=deepcopy([r,s])
                    for prior in ([r,s],[s,r]):
                        p=state(prior);hold=p["temporary_failed_search_query_holds"][0]
                        self.assertEqual(hold["hold_reason"],CONFLICT)
                        self.assertEqual(hold["observed_route_invocations"],0)
                        self.assertEqual(len(hold["attempts"]),2)
                        self.assertEqual({a["search_fingerprint"] for a in hold["attempts"]},
                                         {r["search_result"]["search_fingerprint"],s["search_result"]["search_fingerprint"]})
                        self.assertNotIn(q["phrase"],p["round_preview"]["search_phrases"])
                        retry=state(prior,True)
                        self.assertEqual(retry["explicit_search_refresh_query_ids"],[q["query_id"]])
                        self.assertEqual(retry["round_preview"]["search_phrases"],[q["phrase"]])
                        self.assertFalse(retry["execution_authorized"])
                    self.assertEqual([r,s],frozen)
                    good=Capture("b"*32)
                    actual=start_query_progress(req,[],[r,s],expected_fingerprint=state([r,s],True)["progress_fingerprint"],
                        retry_failed_searches=True,search_reader=good,**OPTS)
                    self.assertEqual(good.refreshes,[q["phrase"]])
                    after=state([r,s,actual]);h=after["temporary_failed_search_query_holds"][0]
                    self.assertEqual(h["hold_reason"],"CLEAN_NO_LEAD_REFRESH_AFTER_ACQUISITION_CONFLICT")
                    self.assertEqual(h["observed_route_invocations"],1)
                    self.assertNotIn(q["phrase"],after["round_preview"]["search_phrases"])
                    later=capture(Capture("c"*32,error="NEW_FAILURE"))
                    self.assertEqual(state([r,s,actual,later])["temporary_failed_search_query_holds"][0]["hold_reason"],CONFLICT)

    def test_cross_query_identity_collision_never_becomes_ordinary_clean_empty(self):
        req,capture,state=context(CASES[0])
        r=capture(Capture("d"*32),dict(OPTS,max_queries=2))
        self.assertEqual(len(r["query_plan"]["queries"]),2)
        p=state([r]);holds=p["temporary_failed_search_query_holds"]
        self.assertEqual(len(holds),2)
        self.assertTrue(all(h["hold_reason"]==CONFLICT and h["observed_route_invocations"]==0 for h in holds))
        self.assertNotIn("temporary_empty_query_holds",p)
        self.assertFalse(set(q["phrase"] for q in r["query_plan"]["queries"])&set(p["round_preview"]["search_phrases"]))

    def test_recovered_collision_never_starves_unresolved_peer_under_one_query_budget(self):
        for name in CASES:
            req,capture,state=context(name)
            r=capture(Capture("d"*32),dict(OPTS,max_queries=2))
            original_ids={q["query_id"] for q in r["query_plan"]["queries"]}
            history=[r];seen=[]
            for identity in ("e"*32,"f"*32):
                p=state(history,True);qid=p["explicit_search_refresh_query_ids"]
                self.assertEqual(len(qid),1)
                self.assertNotIn(qid[0],seen);seen.extend(qid)
                reader=Capture(identity)
                actual=start_query_progress(req,[],history,expected_fingerprint=p["progress_fingerprint"],
                    retry_failed_searches=True,search_reader=reader,**OPTS)
                self.assertEqual(len(reader.refreshes),1);history.append(actual)
            self.assertEqual(set(seen),original_ids)
            after=state(history,True)
            self.assertFalse(set(q["phrase"] for q in r["query_plan"]["queries"])&set(after["round_preview"]["search_phrases"]))
            self.assertNotIn("explicit_search_refresh_query_ids",after)
            self.assertEqual(len(after["temporary_failed_search_query_holds"]),2)
            self.assertTrue(all(h["hold_reason"]=="CLEAN_NO_LEAD_REFRESH_AFTER_ACQUISITION_CONFLICT"
                for h in after["temporary_failed_search_query_holds"]))

    def test_usable_lead_still_routes_even_if_identity_conflicts(self):
        req,capture,state=context(CASES[1])
        r=capture(Capture("e"*32,error="FIXTURE_ERROR"))
        s=start(req,[],[],anchors=[],search_reader=Capture("e"*32,value=[dict(kind="web",url=A)]),
                source_reader=Reader({A:None}),**OPTS)
        done=complete(s,[],recheck_by="2027-01-01T00:00:00Z")
        p=prepare_query_progress(done["next_request"],done["waves"],[r,s],**OPTS)
        q=r["query_plan"]["queries"][0]["phrase"]
        self.assertNotIn("temporary_failed_search_query_holds",p)
        self.assertNotIn(q,p["round_preview"]["search_phrases"])
        self.assertEqual(p["pending_prior_leads"][0]["url"],A)
        self.assertEqual(p["pending_prior_leads"][0]["status"],"FAILED_READ_EXPLICIT_RETRY_REQUIRED")
        self.assertFalse(p["execution_authorized"])

if __name__=="__main__":unittest.main()
