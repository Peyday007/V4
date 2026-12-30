"""Controlled grouped original-window and recovery archive closure."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_archive import pack,unpack,append,complete_and_archive,recover_rounds
from execution_workbench_round import start,complete
from execution_workbench_cli import dispatch
from test_execution_workbench_sources import inputs,A,B,Reader
from test_execution_workbench_continuation import C
from test_execution_workbench_round_deadlines import OPTS,SHORT,LONG
from test_execution_workbench_window_archive import archive_complete,records_for,recover
from test_execution_workbench_window_completion import progress,select,finalize
from test_execution_workbench_review_progress import BODY,record,obs
from test_execution_workbench_review_recovery_completion import checkpoint,finish,recover as recover_checkpoint
from test_execution_workbench_review_recovery_checkpoint import batch

def fixture():
    q,ds=inputs();first=start(q,[],ds[:1],**OPTS,source_reader=Reader({A:BODY}))
    root=archive_complete(pack([]),first,recheck_by=SHORT)
    a=root["archive"];reader=Reader({B:BODY})
    r=start(root["completion"]["next_request"],a,[ds[2],ds[1]],**OPTS,source_reader=reader)
    return a,r,reader,root["completion"]["window_review_receipt"]

class WindowDeadlineTests(unittest.TestCase):
    def test_window_partition_archive_legacy_and_later_append(self):
        a,r,reader,old_receipt=fixture();rows=records_for(r);p=progress(r,rows);chosen=select(p,"SUPPORTS_CONTEXT")
        self.assertEqual(reader.reads,[B])
        with self.assertRaises(ValueError):archive_complete(a,r,rows,recheck_by=LONG)
        result=archive_complete(a,r,rows,recheck_by=LONG,separate_deadlines=True)
        d=result["completion"];receipt=d["window_review_receipt"]
        self.assertEqual(receipt["protocol"],"goal5_untrusted_window_round_completion_v2")
        self.assertEqual(receipt["wave_fingerprints"],[_fingerprint(w) for w in d["waves"][1:]])
        self.assertEqual(receipt["deadline_partition"],d["deadline_partition"])
        self.assertEqual({k:v for k,v in d.items() if k!="window_review_receipt"},complete(r,receipt["notes"],recheck_by=LONG,separate_deadlines=True))
        self.assertEqual(finalize(r,rows,chosen,recheck_by=LONG,separate_deadlines=True),d)
        self.assertEqual(reader.reads,[B])
        arc=result["archive"];f=receipt["receipt_fingerprint"];old=old_receipt["receipt_fingerprint"]
        self.assertEqual(recover(arc,[old,f]),[old_receipt,receipt])
        self.assertEqual(recover_rounds(arc,[r["round_fingerprint"]],expected_fingerprint=arc["archive_fingerprint"]),[r])
        q=d["next_request"];task=next(t for t in d["workbench"]["next_tasks"] if not t["alternatives"])
        tail=start(q,arc,[dict(task_id=task["task_id"],alternative=None,urls=[C])],**OPTS,source_reader=Reader({C:BODY}))
        appended=complete_and_archive(arc,tail,[],expected_fingerprint=arc["archive_fingerprint"],recheck_by=LONG)
        self.assertEqual(recover(appended["archive"],[f,old]),[receipt,old_receipt])
        self.assertEqual(reader.reads,[B])
        cli=dispatch(dict(operation="complete_window_review_and_archive",archive=a,round=r,results=rows,selections=chosen,
            expected_fingerprint=a["archive_fingerprint"],expected_round_fingerprint=r["round_fingerprint"],
            expected_progress_fingerprint=p["progress_fingerprint"],max_chars=64,overlap_chars=16,max_next_windows=128,
            recheck_by=LONG,separate_deadlines=True))
        self.assertEqual(cli,result)

    def test_recovery_preserves_exact_multiwave_and_forgery_rejected(self):
        a,r,reader,_=fixture();rows=records_for(r);rows=[rows[0],*rows]
        p=checkpoint(r,[batch(results=rows)])
        out=finish(a,r,p,recheck_by=LONG,separate_deadlines=True)
        side=out["window_recovery_receipt"];win=out["completion"]["window_review_receipt"]
        self.assertEqual(side["protocol"],"goal5_untrusted_window_recovery_completion_receipt_v2")
        self.assertEqual(side["wave_fingerprints"],win["wave_fingerprints"])
        self.assertEqual(side,recover_checkpoint(out["archive"],side))
        self.assertEqual(reader.reads,[B])
        self.assertEqual({k:v for k,v in out.items() if k!="window_recovery_receipt"},archive_complete(a,r,rows,recheck_by=LONG,separate_deadlines=True))
        bad=copy.deepcopy(side);bad["wave_fingerprints"].reverse()
        bad["receipt_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="receipt_fingerprint"})
        with self.assertRaises(ValueError):recover_checkpoint(out["archive"],bad)
        for kind in ("drop","reverse","mapping","cutoff"):
            b=copy.deepcopy(out["archive"]);old=win["receipt_fingerprint"];receipt=b["window_review_records"].pop(old)
            if kind=="drop":receipt["wave_fingerprints"].pop()
            if kind=="reverse":receipt["wave_fingerprints"].reverse()
            if kind=="mapping":
                part=receipt["deadline_partition"];part["review_mappings"].pop()
                part["partition_fingerprint"]=_fingerprint({k:v for k,v in part.items() if k!="partition_fingerprint"})
            if kind=="cutoff":receipt["recheck_by"]=SHORT
            key=_fingerprint({k:v for k,v in receipt.items() if k!="receipt_fingerprint"})
            receipt["receipt_fingerprint"]=key;b["window_review_records"][key]=receipt
            b["window_review_order"][-1]=key
            b["archive_fingerprint"]=_fingerprint({k:v for k,v in b.items() if k!="archive_fingerprint"})
            with self.assertRaises(ValueError):unpack(b)

    def test_unseen_and_contrary_still_veto(self):
        a,r,_,_=fixture();rows=records_for(r);partial=[rows[0]]
        with self.assertRaisesRegex(ValueError,"unresolved window context"):
            finalize(r,partial,select(progress(r,partial),"SUPPORTS_CONTEXT"),recheck_by=LONG,separate_deadlines=True)
        adverse=records_for(r,"CONTRADICTS")
        with self.assertRaisesRegex(ValueError,"contrary"):
            finalize(r,adverse,[],recheck_by=LONG,separate_deadlines=True)

    def test_recovery_batch_v1_v2_failed_fresh_group_and_cli(self):
        from execution_workbench_review_recovery_completion import recover_window_recovery_receipts
        from test_execution_workbench_review_recovery_completion import chosen
        q,ds=inputs();first=start(q,[],ds[:1],**OPTS,source_reader=Reader({A:BODY}))
        p=checkpoint(first,[batch(results=records_for(first))]);root=finish(pack([]),first,p,recheck_by=SHORT)
        a=root["archive"];first_side=root["window_recovery_receipt"];reader=Reader({B:None})
        r=start(root["completion"]["next_request"],a,[ds[2],ds[1]],**OPTS,source_reader=reader)
        self.assertEqual(reader.reads,[B])
        p2=checkpoint(r,[batch(results=records_for(r))]);out=finish(a,r,p2,recheck_by=LONG,separate_deadlines=True)
        d=out["completion"];s=out["window_recovery_receipt"];arc=out["archive"]
        self.assertEqual(len(s["wave_fingerprints"]),2)
        self.assertEqual(len(d["waves"][-1]["collection"]["missing_reads"]),1)
        self.assertEqual(len(d["waves"][-1]["notes"]),0)
        self.assertEqual(reader.reads,[B])
        expected=[s,first_side];ids=[x["receipt_fingerprint"] for x in expected]
        self.assertEqual(recover_window_recovery_receipts(arc,expected,
            expected_archive_fingerprint=arc["archive_fingerprint"],expected_receipt_fingerprints=ids)["receipts"],expected)
        cli=dispatch(dict(operation="complete_window_recovery_checkpoint_and_archive",archive=a,round=r,checkpoint=p2,
            selections=chosen(p2),expected_archive_fingerprint=a["archive_fingerprint"],expected_round_fingerprint=r["round_fingerprint"],
            expected_checkpoint_fingerprint=p2["checkpoint_fingerprint"],recheck_by=LONG,separate_deadlines=True))
        self.assertEqual(cli,out)
        self.assertEqual(dispatch(dict(operation="recover_window_recovery_receipt",archive=arc,receipt=s,
            expected_archive_fingerprint=arc["archive_fingerprint"],expected_receipt_fingerprint=s["receipt_fingerprint"])),s)

    def test_heldout_competent_manual_parity(self):
        from execution_workbench_window_deadline_benchmark import evaluate
        out=evaluate(repeats=1)
        self.assertEqual(len(out["results"]),4)
        self.assertTrue(all(x["exact_manual_waves_context_and_window_progress"] for x in out["results"]))
        self.assertFalse(out["actual_superiority_proven"])
