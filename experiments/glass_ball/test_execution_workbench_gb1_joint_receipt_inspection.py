"""Metadata-only inspection of controlled exact checkpoint fixtures."""
import json
import stat
import tempfile
import unittest
from copy import deepcopy
from execution_workbench_cli import dispatch
from execution_workbench_gb1_resolution import _canonical
from test_execution_workbench_gb1_joint_receipt_checkpoint import inputs,start
from test_execution_workbench_gb1_joint_receipt_file_cli import command,carrier,attach

def inspect(cp):
    from execution_workbench_gb1_joint_receipt_checkpoint import inspect_joint_receipt_checkpoint
    return inspect_joint_receipt_checkpoint(cp,cp["checkpoint_fingerprint"])

class JointReceiptInspectionTests(unittest.TestCase):
    def test_three_native_shapes_exact_diagnostics_without_receipt_bytes(self):
        for label,same in (("split_documents",True),("omitted_fee",True),("split_documents",False)):
            p,e,docs=inputs(label,same_digest=same);r=start(p,e,docs)
            cp=r["checkpoint"];prior=r["preflight"];old=deepcopy(cp);out=inspect(cp)
            self.assertEqual(out["plan_diagnostics"],{k:v for k,v in prior["plan_preflight"].items() if k!="manifest"})
            self.assertEqual(out["work_event_diagnostics"],{k:v for k,v in prior["work_event_preflight"].items() if k!="manifest"})
            self.assertEqual(out["missing_original_worklist"],prior["missing_original_worklist"])
            self.assertEqual(out["address_version_holds"],prior["address_version_holds"])
            self.assertEqual(out["summary"],cp["summary"]);self.assertEqual(cp,old)
            self.assertFalse(out["receipt_authenticated"]);self.assertFalse(out["execution_authorized"])
            data=_canonical(out)
            self.assertNotIn(b'"data_base64":',data);self.assertNotIn(b'"manifest":',data)
            for doc in docs:self.assertNotIn(doc["data_base64"].encode(),data)
            self.assertLess(len(data),len(_canonical(prior)))

    def test_private_inline_and_attached_exact_diagnostic_cli(self):
        p,e,docs=inputs();cp=start(p,e,docs)["checkpoint"]
        env=dict(operation="inspect_gb1_joint_receipt_checkpoint",checkpoint_fingerprint=cp["checkpoint_fingerprint"])
        expected=inspect(cp);self.assertEqual(dispatch(dict(env,checkpoint=cp)),expected)
        with tempfile.TemporaryDirectory() as folder:
            path,pin=carrier(folder,cp)
            for name,e,flags in (("inline",dict(env,checkpoint=cp),()),("attached",env,attach(path,pin))):
                result,out=command(folder,name,e,*flags)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(json.loads(out.read_bytes())["result"],expected)
                self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
                result,_=command(folder,name,e,*flags);self.assertNotEqual(result.returncode,0)
            for i,flag in enumerate(("--checkpoint-only","--recovery-manifest-only")):
                result,out=command(folder,"bad"+str(i),env,*attach(path,pin),flag)
                self.assertNotEqual(result.returncode,0);self.assertFalse(out.exists())

    def test_pin_and_unknown_fields_rejected(self):
        p,e,docs=inputs();cp=start(p,e,docs)["checkpoint"]
        env=dict(operation="inspect_gb1_joint_receipt_checkpoint",checkpoint=cp,checkpoint_fingerprint="0"*64)
        with self.assertRaises(ValueError):dispatch(env)
        with self.assertRaises(ValueError):dispatch(dict(env,checkpoint_fingerprint=cp["checkpoint_fingerprint"],family="PLAN_REVIEW"))
        bad=deepcopy(cp);bad["originals"][0]["data_base64"]="AAAA"
        with self.assertRaises(ValueError):inspect(bad)

if __name__=="__main__":unittest.main()
