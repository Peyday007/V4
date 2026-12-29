"""Synthetic exact archive retention of bounded-review auxiliary receipts."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from execution_intelligence import _fingerprint
from execution_workbench_archive import pack,unpack,append,complete_and_archive,recover_rounds
from execution_workbench_cli import dispatch
from execution_workbench_round import start
from execution_workbench_sources import plan_review_windows
from test_execution_workbench_round import OPTIONS
from test_execution_workbench_sources import A,B,Reader
from test_execution_workbench_window_completion import fixture,progress,select,CUTOFF,WINDOWS
from test_execution_workbench_review_progress import BODY,record,obs


def records_for(r,classification="SUPPORTS_CONTEXT"):
    c=r["collection"]
    ws=plan_review_windows(r["active_request"],r["directives"],c,
                          expected_fingerprint=c["collection_fingerprint"],**WINDOWS,
                          start_window=0,max_windows=128)["windows"]
    out=[]
    for w in ws:
        for rid in w["review_ids"]:
            out.append(record(w,rid,"OBSERVED",[obs(50,58,classification)]) if w["start"]==0
                       else record(w,rid))
    return out


def archive_complete(a,r,results=None,**options):
    from execution_workbench_archive import complete_window_review_and_archive
    results=records_for(r) if results is None else results
    p=progress(r,results)
    chosen=[dict(review_id=o["review_id"],observation_id=o["observation_id"])
            for o in p["observations"]]
    defaults=dict(WINDOWS,max_next_windows=128,expected_fingerprint=a["archive_fingerprint"],
                  expected_round_fingerprint=r["round_fingerprint"],
                  expected_progress_fingerprint=p["progress_fingerprint"],recheck_by=CUTOFF)
    return complete_window_review_and_archive(a,r,results,chosen,**dict(defaults,**options))


def recover(a,ids):
    from execution_workbench_archive import recover_window_review_receipts
    return recover_window_review_receipts(a,ids,expected_fingerprint=a["archive_fingerprint"])


def rehash(value,field):
    value[field]=_fingerprint({k:v for k,v in value.items() if k!=field})


class WindowArchiveTests(unittest.TestCase):
    def test_atomic_completion_retains_exact_original_round_wave_and_auxiliary(self):
        r,t,ws=fixture();a=pack([])
        before=copy.deepcopy((a,r))
        done=archive_complete(a,r)
        archived=done["archive"];receipt=done["completion"]["window_review_receipt"]
        rid=receipt["receipt_fingerprint"]
        self.assertEqual(archived["protocol"],"goal5_exact_wave_round_window_archive_v3")
        self.assertEqual(archived["window_review_order"],[rid])
        self.assertEqual(archived["window_review_records"][rid],receipt)
        self.assertEqual(unpack(archived),done["completion"]["waves"])
        self.assertEqual(recover_rounds(archived,[r["round_fingerprint"]],
                          expected_fingerprint=archived["archive_fingerprint"]),[r])
        self.assertEqual(recover(archived,[rid]),[receipt])
        self.assertFalse(done["execution_authorized"])
        recover(archived,[rid])[0]["notes"].clear()
        self.assertEqual(recover(archived,[rid]),[receipt])
        self.assertEqual((a,r),before)

    def test_priority_policy_is_bound_to_exact_completion_and_selected_archive_replay(self):
        from execution_workbench_sources import reconcile_review_windows
        r,t,ws=fixture();a=pack([]);results=records_for(r)
        c=r["collection"]
        p=reconcile_review_windows(r["active_request"],r["directives"],c,
                  expected_fingerprint=c["collection_fingerprint"],results=results,
                  **WINDOWS,max_next_windows=128,next_policy="PRIORITY_SHORTEST_SCOPE")
        with self.assertRaises(ValueError):
            archive_complete(a,r,results,expected_progress_fingerprint=p["progress_fingerprint"])
        out=archive_complete(a,r,results,expected_progress_fingerprint=p["progress_fingerprint"],
                             next_policy="PRIORITY_SHORTEST_SCOPE")
        archived=out["archive"];receipt=out["completion"]["window_review_receipt"]
        self.assertEqual(receipt["progress"],p)
        self.assertEqual(recover(archived,[receipt["receipt_fingerprint"]]),[receipt])
        cli=dispatch(dict(operation="complete_window_review_and_archive",archive=a,round=r,
            results=results,selections=receipt["selections"],expected_fingerprint=a["archive_fingerprint"],
            expected_round_fingerprint=r["round_fingerprint"],expected_progress_fingerprint=p["progress_fingerprint"],
            **WINDOWS,max_next_windows=128,recheck_by=CUTOFF,next_policy="PRIORITY_SHORTEST_SCOPE"))
        self.assertEqual(cli,out)
        self.assertEqual(out["completion"]["waves"],archive_complete(a,r,results)["completion"]["waves"])

    def test_ordinary_append_and_completion_preserve_existing_receipt(self):
        r,t,ws=fixture();done=archive_complete(pack([]),r);a=done["archive"]
        receipt=done["completion"]["window_review_receipt"];rid=receipt["receipt_fingerprint"]
        self.assertEqual(append(a,[],expected_fingerprint=a["archive_fingerprint"]),a)
        next_req=done["completion"]["next_request"]
        task=next(t for t in done["completion"]["workbench"]["next_tasks"] if not t["alternatives"])
        ds=[dict(task_id=task["task_id"],alternative=None,urls=[B])]
        second=start(next_req,a,ds,**OPTIONS,source_reader=Reader({B:BODY}))
        ordinary=complete_and_archive(a,second,[],expected_fingerprint=a["archive_fingerprint"],recheck_by=CUTOFF)
        self.assertEqual(recover(ordinary["archive"],[rid]),[receipt])
        self.assertEqual(len(unpack(ordinary["archive"])),2)
        self.assertEqual(unpack(a),done["completion"]["waves"])
        extended=append(a,ordinary["completion"]["waves"][-1:],expected_fingerprint=a["archive_fingerprint"],rounds=[second])
        self.assertEqual(extended,ordinary["archive"])

    def test_continuation_session_archive_preserves_v3_for_both_origin_forms(self):
        from execution_workbench_continuation import ContinuationRoundSession
        r,t,ws=fixture();done=archive_complete(pack([]),r);a=done["archive"]
        receipt=done["completion"]["window_review_receipt"];rid=receipt["receipt_fingerprint"]
        req=done["completion"]["next_request"]
        task=next(t for t in done["completion"]["workbench"]["next_tasks"] if not t["alternatives"])
        c="https://three.example/terms"
        ds=[dict(task_id=task["task_id"],alternative=None,urls=[B,c])]
        prior=start(req,a,ds,**dict(OPTIONS,max_unique_urls=1),source_reader=Reader({B:None}))
        ordinary=complete_and_archive(a,prior,[],expected_fingerprint=a["archive_fingerprint"],recheck_by=CUTOFF)
        old=ordinary["archive"];req=ordinary["completion"]["next_request"]
        selectors=((prior,False),(dict(archive_fingerprint=old["archive_fingerprint"],
                                  round_fingerprint=prior["round_fingerprint"]),False),
                   (dict(archive_fingerprint=old["archive_fingerprint"],
                         round_fingerprints=[prior["round_fingerprint"]]),True))
        for origin,multi in selectors:
            with self.subTest(selector="archive_fingerprint" in origin,multi=multi):
                session=ContinuationRoundSession(req,old,origin,multi=multi,max_urls_per_association=1,max_unique_urls=1)
                manifest=session.preview()
                collected=session.collect(expected_fingerprint=manifest["manifest_fingerprint"],
                                          source_reader=Reader({c:BODY}))
                new=session.complete_and_archive([],expected_round_fingerprint=collected["round_fingerprint"],
                           expected_archive_fingerprint=old["archive_fingerprint"],recheck_by=CUTOFF)["archive"]
                self.assertEqual(new["protocol"],"goal5_exact_wave_round_window_archive_v3")
                self.assertEqual(recover(new,[rid]),[receipt])
                self.assertEqual(len(unpack(new)),3)

    def test_two_auxiliary_receipts_exact_recovery_and_known_contrary(self):
        r,t,ws=fixture();first=archive_complete(pack([]),r,records_for(r,"CONTRADICTS"));a=first["archive"]
        rc=first["completion"]["window_review_receipt"]
        self.assertEqual(next(f["status"] for f in first["completion"]["next_request"]["findings"]
                              if f["task_id"]==t["task_id"]),"CONFLICT")
        task=next(t for t in first["completion"]["workbench"]["next_tasks"] if not t["alternatives"])
        ds=[dict(task_id=task["task_id"],alternative=None,urls=[B])]
        second=start(first["completion"]["next_request"],a,ds,**OPTIONS,source_reader=Reader({B:BODY}))
        done=archive_complete(a,second);b=done["archive"];rc2=done["completion"]["window_review_receipt"]
        ids=[rc["receipt_fingerprint"],rc2["receipt_fingerprint"]]
        self.assertEqual(b["window_review_order"],ids)
        self.assertEqual(recover(b,list(reversed(ids))),[rc2,rc])
        self.assertEqual(len(unpack(b)),2)

    def test_cli_pinned_file_and_old_protocol_compatibility(self):
        r,t,ws=fixture();a=pack([],rounds=[]);results=records_for(r);p=progress(r,results)
        chosen=select(p,"SUPPORTS_CONTEXT")
        done=dispatch(dict(operation="complete_window_review_and_archive",archive=a,round=r,
            results=results,selections=chosen,expected_fingerprint=a["archive_fingerprint"],
            expected_round_fingerprint=r["round_fingerprint"],expected_progress_fingerprint=p["progress_fingerprint"],
            **WINDOWS,max_next_windows=128,recheck_by=CUTOFF))
        b=done["archive"];rid=b["window_review_order"][0]
        self.assertEqual(unpack(a),[])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"fixture.json";raw=json.dumps(b).encode();path.write_bytes(raw)
            result=dispatch(dict(operation="recover_window_review_receipts",
                                archive=dict(archive_path=str(path),archive_sha256=hashlib.sha256(raw).hexdigest()),
                                receipt_fingerprints=[rid],expected_fingerprint=b["archive_fingerprint"]))
            self.assertEqual(result["receipts"],recover(b,[rid]))
            self.assertEqual(path.read_bytes(),raw)

    def test_stale_parent_and_tampered_receipt_fail_closed(self):
        r,t,ws=fixture();a=pack([]);done=archive_complete(a,r);b=done["archive"];rid=b["window_review_order"][0]
        with self.assertRaises(ValueError):archive_complete(a,r,expected_fingerprint=b["archive_fingerprint"])
        with self.assertRaises(ValueError):archive_complete(b,r)
        with self.assertRaises(ValueError):recover(b,["0"*64])
        with self.assertRaises(ValueError):recover(b,[rid,rid])
        bad=copy.deepcopy(b);bad["window_review_order"].clear();rehash(bad,"archive_fingerprint")
        with self.assertRaises(ValueError):unpack(bad)
        bad=copy.deepcopy(b);rc=bad["window_review_records"].pop(rid);rc["wave_fingerprint"]="0"*64
        rehash(rc,"receipt_fingerprint");new=rc["receipt_fingerprint"]
        bad["window_review_records"][new]=rc;bad["window_review_order"]=[new];rehash(bad,"archive_fingerprint")
        with self.assertRaises(ValueError):unpack(bad)
        # An adversarially rehashed but inconsistent progress metric passes
        # self-hash linkage only; exact selected receipt replay rejects it.
        bad=copy.deepcopy(b);rc=bad["window_review_records"].pop(rid)
        rc["progress"]["metrics"]["unseen_associations"]=99
        rehash(rc["progress"],"progress_fingerprint");rehash(rc,"receipt_fingerprint")
        new=rc["receipt_fingerprint"];bad["window_review_records"][new]=rc;bad["window_review_order"]=[new]
        rehash(bad,"archive_fingerprint")
        with self.assertRaises(ValueError):recover(bad,[new])
