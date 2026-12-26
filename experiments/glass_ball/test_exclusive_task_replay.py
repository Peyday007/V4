"""Controlled wire tests, no actual authenticated task, paid path or provider."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import exclusive_task_replay as replay_module

from exclusive_task_replay import MANIFEST_PROTOCOL, replay
from exclusive_task_review import stage
from reviewed_source_priority import fingerprint
from test_exclusive_task_review import fixture, review


def emit(root, role, value):
    p = root / (role + ".json")
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    p.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def manifest(root, artifacts):
    return emit(root, "manifest", {"protocol": MANIFEST_PROTOCOL, "artifacts": artifacts})


class TaskReplay(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inputs = dict(zip(("focus", "source_request", "source_response", "source_summary", "proposals"), fixture()))
        self.hashes = {k:emit(self.root, k, v) for k,v in self.inputs.items()}
        self.pin = manifest(self.root,self.hashes)

    def test_exact_reconstruction_and_cli(self):
        r = replay(self.root,self.pin)
        p = stage(*self.inputs.values())
        self.assertEqual(r["task_packet"],p)
        self.assertEqual(r["task_packet_fingerprint"],fingerprint(p))
        self.assertTrue(r["requires_task_review"])
        self.assertFalse(r["reviewer_authenticated"])
        self.assertFalse(r["rental_authorized"])
        self.assertEqual(r["paid_ready"],0)
        cli = subprocess.run([sys.executable,"exclusive_task_replay.py",str(self.root),self.pin],check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(cli.stdout),r)
        # A wrong manifest pin cannot yield output.
        bad = subprocess.run([sys.executable,"exclusive_task_replay.py",str(self.root),"0"*64],capture_output=True,text=True)
        self.assertNotEqual(bad.returncode,0); self.assertEqual(bad.stdout,"")

    def test_all_deferred_no_response_and_denominator_preserved(self):
        self.hashes["proposals"]=emit(self.root,"proposals",{})
        p=manifest(self.root,self.hashes)
        r=replay(self.root,p)
        self.assertFalse(r["requires_task_review"])
        self.assertEqual(r["task_packet"]["counts"],{"focused":2,"outside_focus":1,"proposed":0,"paid_ready":0})
        self.hashes["task_response"]=emit(self.root,"task_response",review(r["task_packet"],[]))
        with self.assertRaisesRegex(ValueError,"all-deferred"):
            replay(self.root,manifest(self.root,self.hashes),expected_packet_fingerprint=r["task_packet_fingerprint"])

    def test_complete_response_shape_still_holds_and_requires_original_packet_pin(self):
        r=replay(self.root,self.pin);p=r["task_packet"];tid=p["items"][0]["task_id"]
        response=review(p,[{"task_id":tid,"decision":"ADMIT_EXCLUSIVE_TASK","reason":"controlled shape only"}])
        self.hashes["task_response"]=emit(self.root,"task_response",response)
        pin=manifest(self.root,self.hashes)
        for expected in (None,"0"*64):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                replay(self.root,pin,expected_packet_fingerprint=expected)
        got=replay(self.root,pin,expected_packet_fingerprint=fingerprint(p))
        self.assertEqual(got["response_structure"]["structural_admit_count"],1)
        self.assertEqual(got["paid_ready"],0)
        self.assertFalse(got["reviewer_authenticated"]);self.assertFalse(got["rental_authorized"])
        self.hashes["task_response"]=emit(self.root,"task_response",review(p,[]))
        with self.assertRaisesRegex(ValueError,"account for all"):
            replay(self.root,manifest(self.root,self.hashes),expected_packet_fingerprint=fingerprint(p))

    def test_wrong_bytes_manifest_or_extra_input_refused(self):
        for hashes in ({**self.hashes,"packet":"0"*64},{k:v for k,v in self.hashes.items() if k!="source_request"}):
            with self.assertRaisesRegex(ValueError,"roles"):
                replay(self.root,manifest(self.root,hashes))
        self.pin=manifest(self.root,self.hashes)
        (self.root/"focus.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"SHA256"):
            replay(self.root,self.pin)
        self.hashes["focus"]=emit(self.root,"focus",self.inputs["focus"])
        # Rehashing changed source bytes doesn't repair semantic ancestry.
        altered={**self.inputs["source_request"],"ledger_fingerprint":"a"*64}
        self.hashes["source_request"]=emit(self.root,"source_request",altered)
        with self.assertRaisesRegex(ValueError,"context, digest"):
            replay(self.root,manifest(self.root,self.hashes))

    def test_source_request_only_extended_transport_and_total_budget(self):
        source=self.inputs['source_request']
        # Controlled large opaque commitment shape. The actual gate-produced
        # request is independently exercised across V4/V5.
        source['quote_window_indexes']={'fixture':'A'*8000}
        self.inputs['source_response']['request_fingerprint']=fingerprint(source)
        self.inputs['source_summary']['reviewer_identity']['body_fingerprint']=fingerprint(self.inputs['source_response'])
        for role in ('source_request','source_response','source_summary'):
            self.hashes[role]=emit(self.root,role,self.inputs[role])
        pin=manifest(self.root,self.hashes)
        with patch.object(replay_module,'MAX_FILE',4096), \
             patch.object(replay_module,'MAX_SOURCE_REQUEST',16384), \
             patch.object(replay_module,'MAX_TOTAL',32768):
            self.assertTrue(replay(self.root,pin)['requires_task_review'])
            other=self.inputs['proposals'];other['fixture']['required_output']='A'*8000
            self.hashes['proposals']=emit(self.root,'proposals',other)
            with self.assertRaisesRegex(ValueError,'size exceeds bound'):
                replay(self.root,manifest(self.root,self.hashes))
            other['fixture']['required_output']='compare feasible modes'
            self.hashes['proposals']=emit(self.root,'proposals',other)
            pin=manifest(self.root,self.hashes)
            with patch.object(replay_module,'MAX_TOTAL',8192):
                with self.assertRaisesRegex(ValueError,'size exceeds bound'):
                    replay(self.root,pin)
            with patch.object(replay_module,'MAX_SOURCE_REQUEST',4096):
                with self.assertRaisesRegex(ValueError,'size exceeds bound'):
                    replay(self.root,pin)

    def test_duplicate_keys_nonfinite_and_symlink_rejected(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e999}'):
            (self.root/"proposals.json").write_bytes(raw)
            self.hashes["proposals"]=hashlib.sha256(raw).hexdigest()
            with self.assertRaises(ValueError):
                replay(self.root,manifest(self.root,self.hashes))
        path=self.root/"proposals.json";path.unlink()
        outside=self.root/"outside.json";outside.write_bytes(b"{}");path.symlink_to(outside)
        self.hashes["proposals"]=hashlib.sha256(b"{}").hexdigest()
        with self.assertRaises(OSError):
            replay(self.root,manifest(self.root,self.hashes))

if __name__=="__main__":unittest.main()
