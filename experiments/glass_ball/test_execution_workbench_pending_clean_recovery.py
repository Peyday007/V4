"""Synthetic exact no-lead transport recovery; no live commercial research."""
import hashlib
import unittest
from copy import deepcopy
from execution_workbench_queries import _provider_phrase_key
from execution_workbench_query_progress import start_query_progress
from test_execution_workbench_pending_acquisition_conflict import CASES,Capture,context
from test_execution_workbench_search_acquisition import OPTS,REJECTED

RECOVERED="CLEAN_NO_LEAD_REFRESH_AFTER_FAILURE"

class PerPhrase(Capture):
    def search_with_acquisition(self,q):
        self.calls.append(q["phrase"])
        identity=(hashlib.sha256((self.identity+q["phrase"]).encode()).hexdigest()[:32]
                  if self.identity is not None else None)
        return self.value,self.error,dict(id=identity,mode=self.mode,
            provider_key=dict(kind=q["kind"],phrase=_provider_phrase_key(q["phrase"])))

class PendingCleanRecoveryTests(unittest.TestCase):
    def test_clean_refresh_does_not_monopolize_failed_retry_budget(self):
        for name in CASES:
            for rows,error in (([],"FIXTURE_FAILURE"),([REJECTED],None)):
                with self.subTest(name=name,error=error):
                    req,capture,state=context(name)
                    origin=capture(PerPhrase("original",value=rows,error=error),dict(OPTS,max_queries=2))
                    original_ids={q["query_id"] for q in origin["query_plan"]["queries"]}
                    original_phrases={q["phrase"] for q in origin["query_plan"]["queries"]}
                    frozen=deepcopy(origin);history=[origin];seen=[]
                    for identity in ("a"*32,"b"*32):
                        p=state(history,True)
                        qids=p["explicit_search_refresh_query_ids"]
                        self.assertEqual(len(qids),1)
                        self.assertNotIn(qids[0],seen);seen.extend(qids)
                        reader=Capture(identity)
                        actual=start_query_progress(req,[],history,expected_fingerprint=p["progress_fingerprint"],
                            retry_failed_searches=True,search_reader=reader,**OPTS)
                        self.assertEqual(len(reader.refreshes),1)
                        history.append(actual)
                    self.assertEqual(set(seen),original_ids)
                    after=state(history,True)
                    self.assertNotIn("explicit_search_refresh_query_ids",after)
                    self.assertFalse(original_phrases&set(after["round_preview"]["search_phrases"]))
                    holds=after["temporary_failed_search_query_holds"]
                    self.assertEqual(len(holds),2)
                    self.assertTrue(all(h["hold_reason"]==RECOVERED and h["observed_route_invocations"]==2
                        and len(h["attempts"])==2 for h in holds))
                    self.assertFalse(after["execution_authorized"])
                    self.assertEqual(origin,frozen)

    def test_cached_empty_older_clean_and_new_failure_do_not_suppress_recovery(self):
        req,capture,state=context(CASES[0])
        older=capture(Capture("a"*32))
        failure=capture(Capture("b"*32,error="FAILURE"))
        cached=capture(Capture("c"*32,mode="CACHE_REPLAY"))
        legacy=capture(Capture(None,mode="CACHE_UNOBSERVED"))
        q=failure["query_plan"]["queries"][0]
        for prior in ([older,failure,cached],[legacy,cached,failure,older]):
            self.assertEqual(state(prior,True)["explicit_search_refresh_query_ids"],[q["query_id"]])
        recovered=capture(Capture("d"*32))
        # A replay of the old failure retains its original acquisition time.
        replay=capture(Capture("b"*32,mode="CACHE_REPLAY",error="FAILURE"))
        for prior in ([older,failure,cached,recovered,replay],[replay,recovered,failure,cached,older]):
            p=state(prior,True)
            self.assertNotIn("explicit_search_refresh_query_ids",p)
            h=p["temporary_failed_search_query_holds"][0]
            self.assertEqual(h["hold_reason"],RECOVERED)
            self.assertEqual(h["observed_route_invocations"],3)
            self.assertNotIn(q["phrase"],p["round_preview"]["search_phrases"])
        new=capture(Capture("e"*32,error="NEW_FAILURE"))
        self.assertEqual(state([older,failure,cached,recovered,replay,new],True)["explicit_search_refresh_query_ids"],[q["query_id"]])

    def test_explicit_legacy_failure_requires_later_known_clean_not_legacy_empty(self):
        req,capture,state=context(CASES[2])
        class Legacy:
            def __init__(self,fail):self.fail=fail
            def search(self,q):
                if self.fail:raise OSError("Synthetic legacy failure")
                return []
        failed=capture(Legacy(True));unobserved=capture(Legacy(False))
        q=failed["query_plan"]["queries"][0]
        p=state([failed,unobserved],True)
        self.assertIn(q["phrase"],p["round_preview"]["search_phrases"])
        clean=capture(Capture("a"*32))
        p=state([failed,unobserved,clean],True)
        self.assertNotIn(q["phrase"],p["round_preview"]["search_phrases"])
        self.assertEqual(p["temporary_failed_search_query_holds"][0]["hold_reason"],RECOVERED)
        self.assertEqual(p["temporary_failed_search_query_holds"][0]["observed_route_invocations"],1)

if __name__=="__main__":unittest.main()
