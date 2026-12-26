"""Completion preserves exact transport references, not authentication."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_continuation import (
    prepare_continuation_round,prepare_multi_continuation_round,
    start_continuation_round,start_multi_continuation_retained_review_round)
from execution_workbench_round import start,complete
from execution_workbench_cli import dispatch
from test_execution_workbench_sources import inputs,Reader,A,B
from test_execution_workbench_round import OPTIONS,notes

OPTS=dict(max_urls_per_association=1,max_unique_urls=2,max_fresh_reads=2)
DIRECT=dict(OPTIONS,max_queries=0)
CUTOFF="2027-01-01T00:00:00Z"
C="https://fixture.example/novel"

class CompletionLineage(unittest.TestCase):
    def test_direct_completion_preserves_single_origin_and_exact_manifest(self):
        req,ds=inputs()
        old=start(req,[],[ds[1]],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0))
        p=prepare_continuation_round(req,[],old,**OPTS)
        r=start_continuation_round(req,[],old,**OPTS,expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({B:"Fixture B"}))
        out=complete(r,notes(r),recheck_by=CUTOFF)
        self.assertEqual(out["continuation_origin_round_fingerprint"],old["round_fingerprint"])
        self.assertEqual(out["continuation_manifest_fingerprint"],p["manifest_fingerprint"])
        self.assertFalse(out["execution_authorized"])
        manual=start(req,[],[ds[1]],**DIRECT,source_reader=Reader({B:"Fixture B"}))
        plain=complete(manual,notes(manual),recheck_by=CUTOFF)
        self.assertFalse(any(k.startswith("continuation_") for k in plain))
        self.assertNotIn("continuation_manifest_fingerprint",out["waves"][-1])

    def test_retained_multi_completion_references_explicit_origin_receipts(self):
        req,ds=inputs()
        first=start(req,[],[dict(ds[2],urls=[A,C])],**DIRECT,source_reader=Reader({A:"Fixture A"}))
        done=complete(first,[],recheck_by=CUTOFF);cur,waves=done["next_request"],done["waves"]
        assoc={k:ds[1][k] for k in ("task_id","alternative")}
        second=start(cur,waves,[ds[1]],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0,
                    defer_associations=[assoc]))
        origins=[first,second];p=prepare_multi_continuation_round(cur,waves,origins,**OPTS)
        batch=p["continuation"]["retained_review_plan"]["batches"][0]["batch_fingerprint"]
        r=start_multi_continuation_retained_review_round(cur,waves,origins,**OPTS,
            expected_fingerprint=p["manifest_fingerprint"],batch_fingerprint=batch)
        out=dispatch(dict(operation="complete_round",round=r,notes=[dict(n,classification="PARTIAL") for n in notes(r)],recheck_by=None))
        self.assertEqual(out["continuation_origin_round_fingerprints"],[o["round_fingerprint"] for o in origins])
        self.assertEqual(out["continuation_manifest_fingerprint"],p["manifest_fingerprint"])
        self.assertEqual(out["retained_review_selection"],r["retained_review_selection"])
        self.assertEqual(out["waves"][-1]["recheck_by"],CUTOFF)
        self.assertFalse(out["execution_authorized"])
        edited=copy.deepcopy(r);edited["retained_review_selection"]["recheck_by"]="2027-01-02T00:00:00Z"
        edited["round_fingerprint"]=_fingerprint({k:v for k,v in edited.items() if k!="round_fingerprint"})
        with self.assertRaises(ValueError):complete(edited,notes(edited),recheck_by=CUTOFF)
        # Caller still needs the exact original receipts; no fingerprint
        # alone is treated as a source or authorization.
        with self.assertRaises(ValueError):
            prepare_multi_continuation_round(out["next_request"],out["waves"],out["continuation_origin_round_fingerprints"],**OPTS)
        later=prepare_multi_continuation_round(out["next_request"],out["waves"],origins,**OPTS)
        self.assertEqual(later["round_preview"]["fresh_source_urls"],[C])

    def test_malformed_or_ambiguous_reference_set_refused_even_rehashed(self):
        req,ds=inputs();old=start(req,[],[ds[1]],**dict(DIRECT,lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=0))
        p=prepare_continuation_round(req,[],old,**OPTS)
        r=start_continuation_round(req,[],old,**OPTS,expected_fingerprint=p["manifest_fingerprint"],source_reader=Reader({B:"Fixture B"}))
        for mode in ("missing_manifest","missing_origin","malformed","dual","duplicate","wrong_type"):
            bad=copy.deepcopy(r)
            if mode=="missing_manifest":del bad["continuation_manifest_fingerprint"]
            elif mode=="missing_origin":del bad["continuation_origin_round_fingerprint"]
            elif mode=="malformed":bad["continuation_manifest_fingerprint"]="not a hash"
            elif mode=="dual":bad["continuation_origin_round_fingerprints"]=[old["round_fingerprint"]]
            elif mode=="wrong_type":bad["continuation_origin_round_fingerprint"]=[old["round_fingerprint"]]
            else:
                del bad["continuation_origin_round_fingerprint"]
                bad["continuation_origin_round_fingerprints"]=[old["round_fingerprint"]]*2
            bad["round_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="round_fingerprint"})
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                complete(bad,notes(bad),recheck_by=CUTOFF)

if __name__=="__main__":unittest.main()
