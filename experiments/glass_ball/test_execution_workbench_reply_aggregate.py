"""Controlled aggregate report fixtures; no native/inbox access or commerce."""
import copy
import hashlib
import json
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from execution_intelligence import _fingerprint
from execution_workbench import build
from execution_workbench_cli import dispatch
from test_execution_workbench import request

CASES=(
    ("Fixture rental coordination","Operations managers","Equipment access"),
    ("Fixture subscription reconciliation","Finance teams","Monthly reconciliation"),
    ("Fixture digital licenses","Studio teams","Asset licenses"),
    ("Fixture instruction slots","Course organizers","Seat allocation"),
)
CUTOFF="Dec 9, 2026 booking cutoff passed"

def detail(replies=12,threads=10,now=0,before=2,info=4,orders=3,opt=1,auto=1,other=1,calls=8,
           held_orders=2,held_info=3,unreadable=0,reason=CUTOFF):
    return (f"{replies} replies in {threads} threads: {now} answered now, {before} answered before; "
            f"{info} possible information requests, {orders} possible order requests, {opt} opted out, "
            f"{auto} auto-replies, {other} for a person to read in the Instantly unibox. {calls} API calls. "
            f"Held for review: {held_orders} possible orders, {held_info} information requests. "
            f"{unreadable} thread checks incomplete." + (" "+reason if reason else ""))

def packet(case, status="PARTIAL",text=None):
    req=request(*case)
    req["as_of"]="2026-12-30T05:00:00Z"
    if text is None and status=="PARTIAL":text=detail()
    src=dict(source_id="fixture-run-1",workflow_revision="1"*40,serving_revision="2"*40,
             observed_at="2026-12-30T04:59:00Z",scope_fingerprint=build(req)["scope_fingerprint"],
             status=status,detail=text,detail_sha256=hashlib.sha256(text.encode()).hexdigest() if text is not None else None)
    return req,src

class AggregateTests(unittest.TestCase):
    def test_four_mechanisms_and_evidence_states(self):
        from execution_workbench_reply_aggregate import review
        for case in CASES:
            for status,txt,outcome,held in (
                    ("PARTIAL",detail(),"REVIEW_REPORTED_HELD_INTENT",5),
                    ("PARTIAL",detail(info=0,orders=0,before=0,opt=8,held_info=0,held_orders=0),"NO_HELD_INTENT_REPORTED",0),
                    ("FAILED",detail(reason=CUTOFF+" incomplete reply pagination"),"INCOMPLETE_READ",None),
                    ("FAILED",detail(held_info=2,unreadable=1),"INCOMPLETE_READ",None),
                    ("FAILED","Could not verify the campaign reply list. No replies sent.","NO_AGGREGATE_RECEIPT",None),
                    ("DONE","dry run: order form and 3 card files present; no network","NO_AGGREGATE_RECEIPT",None),
                    ("NEEDS_OWNER","no Instantly key: the campaign sends, but replies wait in the Instantly unibox","NO_AGGREGATE_RECEIPT",None),
                    (None,None,"NO_AGGREGATE_RECEIPT",None)):
                with self.subTest(case=case[0],outcome=outcome,status=status):
                    req,src=packet(case,status,txt)
                    r=review(req,src,expected_request_fingerprint=_fingerprint(req))
                    self.assertEqual(r["decision_state"],outcome)
                    self.assertEqual(r["complete_held_intent_count"],held)
                    self.assertIsNone(r["paid_orders"])
                    self.assertIsNone(r["eligible_units"])
                    self.assertIsNone(r["conversion"])
                    self.assertIsNone(r["customer_outcomes"])
                    self.assertIsNone(r["cleared_net_cash"])
                    self.assertFalse(r["source_context_authenticated"])
                    self.assertFalse(r["execution_authorized"])
                    self.assertFalse(r["independent_review_authenticated"])
                    self.assertEqual(r["source"],src)
                    self.assertEqual(r,dispatch(dict(operation="review_reply_aggregate",request=req,
                        source=src,expected_request_fingerprint=_fingerprint(req))))
                    if outcome=="INCOMPLETE_READ":self.assertIsNotNone(r["observed_counts"])
                    if outcome=="NO_AGGREGATE_RECEIPT":self.assertIsNone(r["observed_counts"])

    def test_inconsistent_rehashed_receipts_and_scope_rejected(self):
        from execution_workbench_reply_aggregate import review
        req,src=packet(CASES[0])
        for txt in (detail(threads=11),detail(replies=9),detail(held_orders=4),
                    detail(before=1),detail(unreadable=1),detail(reason=CUTOFF+" incomplete reply pagination"),
                    detail()+" raw inbox contents",detail().replace("12 replies","012 replies")):
            changed=dict(src,detail=txt,detail_sha256=hashlib.sha256(txt.encode()).hexdigest())
            with self.assertRaises(ValueError):review(req,changed,expected_request_fingerprint=_fingerprint(req))
        for changed in (dict(src,scope_fingerprint="0"*64),dict(src,detail_sha256="0"*64),
                        dict(src,observed_at="2026-12-30T05:01:00Z"),dict(src,serving_revision="wrong"),
                        dict(src,raw_inbox="forbidden")):
            with self.assertRaises(ValueError):review(req,changed,expected_request_fingerprint=_fingerprint(req))
        with self.assertRaises(ValueError):review(req,src,expected_request_fingerprint="0"*64)

    def test_reported_send_or_unverified_revision_does_not_clear_hold(self):
        from execution_workbench_reply_aggregate import review
        req,src=packet(CASES[0],text=detail(now=1,held_info=2))
        r=review(req,src,expected_request_fingerprint=_fingerprint(req))
        self.assertEqual(r["decision_state"],"REPORTED_SEND_REQUIRES_RECONCILIATION")
        self.assertIsNone(r["complete_held_intent_count"])
        self.assertEqual(r["observed_counts"]["answered_now"],1)
        req,src=packet(CASES[0])
        r=review(req,dict(src,serving_revision=None),expected_request_fingerprint=_fingerprint(req))
        self.assertEqual(r["decision_state"],"VERSION_UNCONFIRMED")
        self.assertIsNone(r["complete_held_intent_count"])

    def test_no_held_detail_and_unknown_failed_send_reconciliation(self):
        from execution_workbench_reply_aggregate import review
        for case in CASES:
            for status,txt,outcome,deficit in (
                ("DONE",detail(before=7).split(" Held for review:")[0],"NO_HELD_DETAIL",0),
                ("PARTIAL",detail(now=1).split(" Held for review:")[0],"REPORTED_SEND_REQUIRES_RECONCILIATION",4),
                ("FAILED",detail().split(" Held for review:")[0],"REPORTED_SEND_REQUIRES_RECONCILIATION",5),
                ("FAILED",detail(held_orders=1),"REPORTED_SEND_REQUIRES_RECONCILIATION",1)):
                req,src=packet(case,status,txt)
                r=review(req,src,expected_request_fingerprint=_fingerprint(req))
                self.assertEqual(r["decision_state"],outcome)
                self.assertEqual(r["unaccounted_positive_count"],deficit)
                self.assertIsNone(r["complete_held_intent_count"])
        req,src=packet(CASES[0],"FAILED",detail())
        with self.assertRaises(ValueError):review(req,src,expected_request_fingerprint=_fingerprint(req))

    def test_private_cli_output_exclusive(self):
        req,src=packet(CASES[0]);env=dict(operation="review_reply_aggregate",request=req,
            source=src,expected_request_fingerprint=_fingerprint(req))
        with tempfile.TemporaryDirectory() as temp:
            ip=Path(temp)/"input.json";op=Path(temp)/"output.json";raw=json.dumps(env).encode();ip.write_bytes(raw)
            argv=[sys.executable,str(Path(__file__).with_name("execution_workbench_cli.py")),"--input",str(ip),
                  "--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(op)]
            result=subprocess.run(argv,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            original=op.read_bytes()
            self.assertEqual(stat.S_IMODE(op.stat().st_mode),0o600)
            self.assertEqual(json.loads(original)["result"],dispatch(env))
            self.assertNotEqual(subprocess.run(argv,capture_output=True,text=True).returncode,0)
            self.assertEqual(op.read_bytes(),original)
