"""Synthetic original-round integration; no real source or admission."""
import copy
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_cli import dispatch
from execution_workbench_round import start,complete
from execution_workbench_sources import plan_review_windows,reconcile_review_windows
from test_execution_workbench import request,run
from test_execution_workbench_sources import A,B,Reader
from test_execution_workbench_round import OPTIONS
from test_execution_workbench_review_progress import BODY,OPTIONS as WINDOWS,record,obs

CUTOFF="2027-01-01T00:00:00Z"


def fixture(missing=False,req=None):
    q=request() if req is None else req
    t=next(t for t in run(q)["next_tasks"] if t["lever"]=="buyer")
    urls=[A,B] if missing else [A]
    ds=[dict(task_id=t["task_id"],alternative=None,urls=urls)]
    r=start(q,[],ds,**dict(OPTIONS,max_urls_per_association=2),source_reader=Reader({A:BODY,B:None}))
    c=r["collection"]
    p=plan_review_windows(r["active_request"],r["directives"],c,
                          expected_fingerprint=c["collection_fingerprint"],**WINDOWS,
                          start_window=0,max_windows=128)
    return r,t,p["windows"]


def progress(r,results):
    c=r["collection"]
    return reconcile_review_windows(r["active_request"],r["directives"],c,
                                    expected_fingerprint=c["collection_fingerprint"],
                                    results=results,**WINDOWS,max_next_windows=128)


def select(p,classification):
    return [dict(review_id=o["review_id"],observation_id=o["observation_id"])
            for o in p["observations"] if o["classification"]==classification]


def finalize(r,results,selections,**kw):
    from execution_workbench_round import complete_window_review_round
    options=dict(WINDOWS,max_next_windows=128,expected_round_fingerprint=r["round_fingerprint"],
                 expected_progress_fingerprint=progress(r,results)["progress_fingerprint"],recheck_by=CUTOFF)
    return complete_window_review_round(r,results,selections,**dict(options,**kw))


class WindowCompletionTests(unittest.TestCase):
    def test_explicit_complete_selection_reuses_original_round_and_notes(self):
        r,t,ws=fixture(); rid=ws[0]["review_ids"][0]
        records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),
                 record(ws[1],rid,"OBSERVED",[obs(50,58)]),record(ws[2],rid)]
        p=progress(r,records); chosen=select(p,"SUPPORTS_CONTEXT")
        before=copy.deepcopy((r,records,chosen))
        out=finalize(r,records,chosen)
        bridged=out["window_review_receipt"]
        self.assertEqual(len(bridged["notes"]),1)
        self.assertEqual(bridged["notes"][0]["quote"],BODY[50:58])
        self.assertEqual(bridged["progress"]["metrics"]["avoided_duplicate_observations"],1)
        self.assertEqual(bridged["progress"],p)
        self.assertEqual(bridged["round_fingerprint"],r["round_fingerprint"])
        self.assertEqual(bridged["wave_fingerprint"],_fingerprint(out["waves"][-1]))
        self.assertEqual(bridged["recheck_by"],CUTOFF)
        self.assertEqual({k:v for k,v in out.items() if k!="window_review_receipt"},
                         complete(r,bridged["notes"],recheck_by=CUTOFF))
        self.assertEqual(next(f["status"] for f in out["next_request"]["findings"]
                              if f["task_id"]==t["task_id"]),"CONTEXT_READY")
        self.assertFalse(out["execution_authorized"])
        self.assertFalse(bridged["independent_review_authenticated"])
        bridged["progress"]["results"].clear()
        out["waves"][0]["collection"]["pages"].clear()
        self.assertEqual((r,records,chosen),before)

    def test_three_mechanisms_match_competent_explicit_note_completion(self):
        for mechanism,buyer,offer in (("Fixture equipment rental","Contractors","Equipment"),
                ("Fixture monthly reconciliation","Firms","Subscription"),
                ("Fixture digital licensing","Studios","Rights")):
            with self.subTest(mechanism=mechanism):
                r,t,ws=fixture(req=request(mechanism,buyer,offer))
                rid=ws[0]["review_ids"][0]
                records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),record(ws[1],rid),record(ws[2],rid)]
                p=progress(r,records)
                expected=[dict(review_id=rid,quote=BODY[50:58],classification="SUPPORTS_CONTEXT",
                               claim="Synthetic scoped observation",decision_effect="Verify decision condition")]
                bridge=finalize(r,records,select(p,"SUPPORTS_CONTEXT"))
                self.assertEqual(bridge["window_review_receipt"]["notes"],expected)
                self.assertEqual({k:v for k,v in bridge.items() if k!="window_review_receipt"},
                                 complete(r,expected,recheck_by=CUTOFF))

    def test_incomplete_or_unknown_context_cannot_become_support(self):
        r,t,ws=fixture();rid=ws[0]["review_ids"][0]
        support=record(ws[0],rid,"OBSERVED",[obs(50,58)])
        for records in ([support],
                        [support,record(ws[1],rid,"NEEDS_CONTEXT"),record(ws[2],rid)],
                        [support,record(ws[1],rid,"OBSERVED",[obs(50,58,"PARTIAL")]),record(ws[2],rid)]):
            with self.subTest(records=records),self.assertRaisesRegex(ValueError,"unresolved window context"):
                finalize(r,records,select(progress(r,records),"SUPPORTS_CONTEXT"))
        partial=[support,record(ws[1],rid,"OBSERVED",[obs(50,58,"PARTIAL")]),record(ws[2],rid)]
        out=finalize(r,partial,select(progress(r,partial),"PARTIAL"))
        self.assertFalse(any(f["status"]=="CONTEXT_READY" and f["task_id"]==t["task_id"]
                             for f in out["next_request"]["findings"]))

    def test_contrary_selection_cannot_be_replaced_with_support_or_partial(self):
        r,t,ws=fixture();rid=ws[0]["review_ids"][0]
        records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),
                 record(ws[1],rid,"OBSERVED",[obs(50,58,"CONTRADICTS"),obs(50,58,"PARTIAL")])]
        p=progress(r,records)
        for classification in ("SUPPORTS_CONTEXT","PARTIAL"):
            with self.subTest(classification=classification),self.assertRaisesRegex(ValueError,"contrary"):
                finalize(r,records,select(p,classification))
        with self.assertRaisesRegex(ValueError,"known contrary"):
            finalize(r,records,[])
        out=finalize(r,records,select(p,"CONTRADICTS"))
        self.assertEqual(next(f["status"] for f in out["next_request"]["findings"]
                              if f["task_id"]==t["task_id"]),"CONFLICT")
        self.assertEqual(out["window_review_receipt"]["progress"]["metrics"]["unseen_associations"],1)

    def test_missing_original_read_not_overridden_by_complete_windows(self):
        r,t,ws=fixture(missing=True);rid=ws[0]["review_ids"][0]
        records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),record(ws[1],rid),record(ws[2],rid)]
        out=finalize(r,records,select(progress(r,records),"SUPPORTS_CONTEXT"))
        self.assertTrue(out["window_review_receipt"]["progress"]["missing_reads"])
        self.assertFalse(any(f["status"]=="CONTEXT_READY" and f["task_id"]==t["task_id"]
                             for f in out["next_request"]["findings"]))

    def test_retained_round_original_cutoff_and_wave_lineage(self):
        from execution_workbench_cache import plan_retained_reviews
        from execution_workbench_round import start_retained_review_round
        r,t,ws=fixture()
        prior=complete(r,[],recheck_by=CUTOFF)
        sheet=plan_retained_reviews(prior["next_request"],prior["waves"])
        exact=start_retained_review_round(prior["next_request"],prior["waves"],sheet,
                                          sheet["batches"][0]["batch_fingerprint"])
        c=exact["collection"]
        ws=plan_review_windows(exact["active_request"],exact["directives"],c,
                                expected_fingerprint=c["collection_fingerprint"],**WINDOWS,
                                start_window=0,max_windows=128)["windows"]
        rid=ws[0]["review_ids"][0]
        records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),record(ws[1],rid),record(ws[2],rid)]
        chosen=select(progress(exact,records),"SUPPORTS_CONTEXT")
        out=finalize(exact,records,chosen,recheck_by=None)
        self.assertEqual(c["metrics"]["reader_calls"],0)
        self.assertEqual(out["waves"][:-1],prior["waves"])
        self.assertEqual(out["waves"][-1]["recheck_by"],CUTOFF)
        self.assertEqual(out["window_review_receipt"]["recheck_by"],CUTOFF)
        with self.assertRaises(ValueError):
            finalize(exact,records,chosen,recheck_by="2027-01-02T00:00:00Z")

    def test_duplicate_progress_original_inputs_retained_for_exact_replay(self):
        r,t,ws=fixture();rid=ws[0]["review_ids"][0]
        records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),record(ws[1],rid),record(ws[2],rid)]
        records.append(copy.deepcopy(records[0]))
        p=progress(r,records);chosen=select(p,"SUPPORTS_CONTEXT")
        receipt=finalize(r,records,chosen)["window_review_receipt"]
        self.assertEqual(receipt["progress"]["metrics"]["duplicate_results"],1)
        self.assertEqual(progress(r,receipt["submitted_results"]),p)

    def test_cli_no_selector_does_not_auto_admit_and_tamper_fails(self):
        r,t,ws=fixture();rid=ws[0]["review_ids"][0]
        records=[record(ws[0],rid,"OBSERVED",[obs(50,58)]),record(ws[1],rid),record(ws[2],rid)]
        p=progress(r,records); chosen=select(p,"SUPPORTS_CONTEXT")
        out=finalize(r,records,[])
        self.assertEqual(out["window_review_receipt"]["notes"],[])
        self.assertEqual(out["window_review_receipt"]["unselected_review_ids"],[rid])
        self.assertEqual(out,dispatch(dict(operation="complete_window_review_round",round=r,
             results=records,selections=[],**WINDOWS,max_next_windows=128,
             expected_progress_fingerprint=p["progress_fingerprint"],expected_round_fingerprint=r["round_fingerprint"],recheck_by=CUTOFF)))
        for selection in ([dict(chosen[0],review_id="foreign")],
                          [dict(chosen[0],observation_id="foreign")],chosen*2):
            with self.assertRaises(ValueError):finalize(r,records,selection)
        with self.assertRaises(ValueError):finalize(r,records,chosen,expected_progress_fingerprint="bad")
        with self.assertRaises(ValueError):finalize(r,records,chosen,expected_round_fingerprint="bad")
        changed=copy.deepcopy(r);changed["unresolved"]=[]
        # Ensure actual round field change even when already empty.
        changed["execution_authorized"]=True
        with self.assertRaises(ValueError):finalize(changed,records,chosen)
        # Same selected results but changed approved progress parameters.
        with self.assertRaises(ValueError):finalize(r,records,chosen,max_next_windows=1)
