"""Explicit local carrier exports over controlled fixtures only."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from execution_workbench_cli import dispatch
from execution_workbench_gb1_resolution import _canonical
from test_execution_workbench_gb1_joint_receipt_checkpoint import inputs,start,append

# Import controlled helper module, not a business case.
from test_execution_workbench_gb1_joint_receipt_recovery import bundle,route,event_case,event_route,joint,AS_OF

def export(cp,family,expected=None):
    from execution_workbench_gb1_joint_receipt_checkpoint import export_joint_receipt_checkpoint_manifest
    return export_joint_receipt_checkpoint_manifest(cp,cp["checkpoint_fingerprint"] if expected is None else expected,family=family)

def env(cp,family):
    return dict(operation="export_gb1_joint_receipt_checkpoint_manifest",checkpoint=cp,
                checkpoint_fingerprint=cp["checkpoint_fingerprint"],family=family)

def cli(envelope,folder,raw=False):
    src=Path(folder)/"in";dst=Path(folder)/"out";data=json.dumps(envelope).encode();src.write_bytes(data)
    args=[sys.executable,"execution_workbench_cli.py","--input",str(src),"--sha256",
          hashlib.sha256(data).hexdigest(),"--output",str(dst)]
    if raw:args.append("--recovery-manifest-only")
    return subprocess.run(args,capture_output=True),dst

class JointReceiptExportTests(unittest.TestCase):
    def test_selected_native_exact_parity_and_unselected_diagnostics_no_duplicate_pool(self):
        import execution_workbench_gb1_recovery as core
        for label in ("split_documents","omitted_fee","complete"):
            p,e,docs=inputs(label);r=start(p,e);r=append(r["checkpoint"],docs);cp=r["checkpoint"]
            prior=deepcopy(cp);full=joint(p,e,docs)
            for family,key,other in (("PLAN_REVIEW","plan_preflight","work_event_preflight"),
                                      ("WORK_EVENT","work_event_preflight","plan_preflight")):
                with patch.object(core.base64,"b64decode",wraps=core.base64.b64decode) as decode:
                    x=export(cp,family)
                    self.assertEqual(decode.call_count,len(docs))
                self.assertEqual(x["manifest"],full[key]["manifest"])
                self.assertEqual(x["manifest_sha256"],hashlib.sha256(_canonical(x["manifest"])).hexdigest())
                self.assertEqual(x["native_diagnostics"],{k:v for k,v in full[key].items() if k!="manifest"})
                self.assertEqual(x["other_native_diagnostics"],{k:v for k,v in full[other].items() if k!="manifest"})
                self.assertEqual(x["joint_missing_original_worklist"],full["missing_original_worklist"])
                self.assertEqual(x["joint_address_version_holds"],full["address_version_holds"])
                self.assertEqual(x["joint_status"],full["status"])
                self.assertFalse(x["execution_authorized"]);self.assertFalse(x["receipt_authenticated"])
                self.assertNotIn("checkpoint",x)
                self.assertEqual(dispatch(env(cp,family)),x)
            self.assertEqual(cp,prior)

    def test_raw_native_cli_exact_bytes_and_private_exclusive(self):
        p,e,docs=inputs();cp=start(p,e,docs)["checkpoint"];full=joint(p,e,docs)
        for family,key in (("PLAN_REVIEW","plan_preflight"),("WORK_EVENT","work_event_preflight")):
            with tempfile.TemporaryDirectory() as folder:
                args=env(cp,family);r,path=cli(args,folder,True)
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(path.read_bytes(),_canonical(full[key]["manifest"]))
                self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
                before=path.read_bytes();r,_=cli(args,folder,True)
                self.assertNotEqual(r.returncode,0);self.assertEqual(path.read_bytes(),before)
            with tempfile.TemporaryDirectory() as folder:
                r,path=cli(args,folder)
                self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
                self.assertEqual(json.loads(path.read_bytes())["result"],export(cp,family))

    def test_raw_version_hold_refused_without_erasing_native_carrier_diagnostics(self):
        p,e,docs=inputs(same_digest=False);cp=start(p,e,docs)["checkpoint"]
        for family in ("PLAN_REVIEW","WORK_EVENT"):
            result=export(cp,family);self.assertEqual(result["joint_status"],"HOLD_DISTINCT_ADDRESS_VERSIONS")
            self.assertTrue(result["joint_address_version_holds"]);self.assertFalse(result["raw_manifest_allowed"])
            self.assertIsNotNone(result["manifest"])
            with tempfile.TemporaryDirectory() as folder:
                r,path=cli(env(cp,family),folder,True)
                self.assertNotEqual(r.returncode,0);self.assertFalse(path.exists())

    def test_absent_native_event_addresses_refuse_raw_retaining_plan_holds(self):
        p=[route(bundle()["ordinary"])];e=[event_route(event_case("no_claims"))]
        cp=start(p,e)["checkpoint"];out=export(cp,"WORK_EVENT")
        self.assertIsNone(out["manifest"]);self.assertIsNone(out["manifest_sha256"])
        self.assertFalse(out["raw_manifest_allowed"]);self.assertTrue(out["joint_missing_original_worklist"])
        with tempfile.TemporaryDirectory() as folder:
            r,path=cli(env(cp,"WORK_EVENT"),folder,True)
            self.assertNotEqual(r.returncode,0);self.assertFalse(path.exists())

    def test_invalid_family_and_wrong_checkpoint_pin_fail_closed(self):
        p,e,docs=inputs();cp=start(p,e,docs)["checkpoint"]
        for family in ("plan",None,["PLAN_REVIEW"],"BOTH"):
            with self.subTest(family=family),self.assertRaises(ValueError):export(cp,family)
        with self.assertRaises(ValueError):export(cp,"PLAN_REVIEW","0"*64)
        bad=deepcopy(cp);bad["originals"][0]["data_base64"]="AAAA"
        with self.assertRaises(ValueError):export(bad,"WORK_EVENT")
        bad=env(cp,"PLAN_REVIEW");bad["originals"]=[]
        with self.assertRaises(ValueError):dispatch(bad)
        # A preflight with missing supplied bytes may be a useful partial carrier,
        # but it is held, not a decision, receipt proof or approval.
        cp=start(p,e)["checkpoint"];x=export(cp,"PLAN_REVIEW")
        self.assertEqual(x["status"],"HOLD_MISSING_ORIGINAL_BYTES");self.assertTrue(x["raw_manifest_allowed"])
        self.assertFalse(x["execution_authorized"])

if __name__=="__main__":unittest.main()
