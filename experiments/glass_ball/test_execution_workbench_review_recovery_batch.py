"""Exact batch archive recovery, synthetic geometries only."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import execution_workbench_archive as archive_module
from execution_workbench_archive import pack
from execution_workbench_cli import dispatch
from execution_workbench_round import start
from execution_workbench import build
from execution_workbench_sources import plan_review_windows
from test_execution_workbench_window_completion import fixture,WINDOWS
from test_execution_workbench_round import OPTIONS
from test_execution_workbench_sources import Reader
from test_execution_workbench_review_recovery_completion import checkpoint,finish,recover
from test_execution_workbench_review_recovery_checkpoint import batch
from test_execution_workbench_review_recovery import failure
from test_execution_workbench_review_progress import record
from test_execution_workbench import request


def history(mechanism="Fixture serviced access",lengths=(80,160,350)):
    req=request(mechanism,"Fixture buyer","Fixture offer");a=pack([]);sidecars=[]
    readers=[]
    for i,n in enumerate(lengths):
        work=build(req)
        task=next(t for t in work["next_tasks"] if not t["alternatives"])
        url=f"https://batch-fixture-{i}.example/context"
        rd=Reader({url:("Fixture text. "*100)[:n]});readers.append(rd)
        r=start(req,a,[dict(task_id=task["task_id"],alternative=None,urls=[url])],
            **OPTIONS,source_reader=rd)
        c=r["collection"];ws=plan_review_windows(r["active_request"],r["directives"],c,
            expected_fingerprint=c["collection_fingerprint"],**WINDOWS,start_window=0,max_windows=128)["windows"]
        f=failure(ws[0],ws[0]["review_ids"],"failure"+str(i),"EMPTY_RESPONSE")
        rows=[record(w,rid) for w in ws for rid in w["review_ids"]]
        p=checkpoint(r,[batch(attempts=[f]),batch(results=rows)])
        d=finish(a,r,p,[]);a=d["archive"];req=d["completion"]["next_request"]
        sidecars.append(d["window_recovery_receipt"])
    return a,sidecars,readers


def recover_batch(a,sidecars,**kwargs):
    from execution_workbench_review_recovery_completion import recover_window_recovery_receipts
    opts=dict(expected_archive_fingerprint=a["archive_fingerprint"],
        expected_receipt_fingerprints=[s["receipt_fingerprint"] for s in sidecars])
    return recover_window_recovery_receipts(a,sidecars,**dict(opts,**kwargs))


class BatchRecoveryTests(unittest.TestCase):
    def test_exact_individual_parity_and_archive_decode_reduction_across_geometries(self):
        for mech,lengths in (("Fixture delivery",(80,160,350)),("Fixture rental",(120,270,400)),
                             ("Fixture license",(80,100,160,260))):
            a,sidecars,readers=history(mech,lengths);sidecars=list(reversed(sidecars))
            before=deepcopy((a,sidecars))
            with patch.object(archive_module,"_decode",wraps=archive_module._decode) as dec:
                expected=[recover(a,s) for s in sidecars]
                separate_calls=dec.call_count
            with patch.object(archive_module,"_decode",wraps=archive_module._decode) as dec:
                out=recover_batch(a,sidecars)
                batch_calls=dec.call_count
            self.assertEqual(out["receipts"],expected)
            self.assertEqual(out["receipt_fingerprints"],[s["receipt_fingerprint"] for s in sidecars])
            self.assertEqual(separate_calls,len(sidecars))
            self.assertEqual(batch_calls,1)
            self.assertEqual(out["metrics"]["distinct_original_rounds"],len(sidecars))
            self.assertEqual(out["metrics"]["distinct_window_receipts"],len(sidecars))
            self.assertEqual(out["metrics"]["archive_selector_calls"],1)
            self.assertFalse(out["execution_authorized"])
            self.assertEqual([len(r.reads) for r in readers],[1]*len(readers))
            self.assertEqual(out,dispatch(dict(operation="recover_window_recovery_receipts",
                archive=a,receipts=sidecars,expected_archive_fingerprint=a["archive_fingerprint"],
                expected_receipt_fingerprints=out["receipt_fingerprints"])))
            out["receipts"][0]["checkpoint"]["batches"].clear()
            self.assertEqual((a,sidecars),before)

    def test_joint_archive_selection_exact_existing_parity_and_distinct_round_validation(self):
        a,sidecars,_=history(lengths=(80,160,350))
        round_ids=[s["round_fingerprint"] for s in sidecars]
        window_ids=[s["window_receipt_fingerprint"] for s in reversed(sidecars)]
        from execution_workbench_archive import recover_rounds,recover_window_review_receipts,recover_rounds_and_window_receipts
        expected=(recover_rounds(a,round_ids,expected_fingerprint=a["archive_fingerprint"]),
            recover_window_review_receipts(a,window_ids,expected_fingerprint=a["archive_fingerprint"]))
        with patch.object(archive_module,"_decode",wraps=archive_module._decode) as dec, \
             patch.object(archive_module,"_checked_round",wraps=archive_module._checked_round) as checked:
            result=recover_rounds_and_window_receipts(a,round_ids,window_ids,expected_fingerprint=a["archive_fingerprint"])
            self.assertEqual(dec.call_count,1)
            self.assertEqual(checked.call_count,len(round_ids))
        self.assertEqual(result,expected)
        with self.assertRaises(ValueError):
            recover_rounds_and_window_receipts(a,round_ids,["0"*64],expected_fingerprint=a["archive_fingerprint"])
        result[0][0]["collection"]["pages"].clear()
        self.assertEqual(recover_rounds(a,round_ids,expected_fingerprint=a["archive_fingerprint"]),expected[0])

    def test_distinct_failure_histories_same_original_shared_selector(self):
        from test_execution_workbench_window_archive import records_for
        r,t,w=fixture();a=pack([]);rows=records_for(r)
        p=checkpoint(r,[batch(attempts=[failure(w[0],w[0]["review_ids"],"empty","EMPTY_RESPONSE")]),batch(results=rows)])
        q=checkpoint(r,[batch(attempts=[failure(w[0],w[0]["review_ids"],"quota","BUDGET_OR_QUOTA")]),batch(results=rows)])
        out=finish(a,r,p);other=finish(a,r,q)
        self.assertEqual(out["archive"],other["archive"])
        sides=[out["window_recovery_receipt"],other["window_recovery_receipt"]]
        recovered=recover_batch(out["archive"],sides)
        self.assertEqual(recovered["receipts"],sides)
        self.assertEqual(recovered["metrics"]["distinct_original_rounds"],1)
        self.assertEqual(recovered["metrics"]["distinct_window_receipts"],1)
        self.assertEqual(recovered["metrics"]["distinct_checkpoint_replays"],2)
        self.assertNotEqual(sides[0]["checkpoint_fingerprint"],sides[1]["checkpoint_fingerprint"])

    def test_tampered_missing_wrong_order_duplicate_or_oversized_fail_closed(self):
        a,s,_=history(lengths=(80,160))
        with self.assertRaises(ValueError):recover_batch(a,s,expected_receipt_fingerprints=list(reversed([x["receipt_fingerprint"] for x in s])))
        with self.assertRaises(ValueError):recover_batch(a,[s[0],s[0]])
        with self.assertRaises(ValueError):recover_batch(a,[])
        with self.assertRaises(ValueError):recover_batch(a,[s[0]]*17)
        with self.assertRaises(ValueError):recover_batch(a,s,expected_archive_fingerprint="wrong")
        q=deepcopy(s);q[1]["checkpoint"]["batches"].clear()
        with self.assertRaises(ValueError):recover_batch(a,q)
        earlier,_,_=history(lengths=(80,))
        with self.assertRaises(ValueError):recover_batch(earlier,s)

if __name__=="__main__":
    unittest.main()
