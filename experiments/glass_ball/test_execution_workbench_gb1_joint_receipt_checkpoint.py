"""Controlled G2 shapes and synthetic shared-address variants, no private receipts."""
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
from execution_workbench_gb1 import _gb1_digest
from test_execution_workbench_gb1_joint_receipt_recovery import (
    bundle,route,event_case,event_route,retarget_synthetic_plan,joint,AS_OF,
)

def inputs(label="split_documents",same_digest=True):
    case=event_case(label);docs=deepcopy(case["manual"]["routes"][0]["receipts"])
    return [route(retarget_synthetic_plan(bundle()["ordinary"],docs[0],same_digest=same_digest))],[event_route(case)],docs

def start(p,e,docs=()):
    from execution_workbench_gb1_joint_receipt_checkpoint import start_joint_receipt_checkpoint
    return start_joint_receipt_checkpoint(p,e,list(docs),origin="FIXTURE",as_of=AS_OF)

def append(cp,docs=(),expected=None):
    from execution_workbench_gb1_joint_receipt_checkpoint import append_joint_receipt_checkpoint
    return append_joint_receipt_checkpoint(cp,cp["checkpoint_fingerprint"] if expected is None else expected,list(docs))

class JointReceiptCheckpointTests(unittest.TestCase):
    def test_incremental_exact_full_preflight_parity_and_chain(self):
        p,e,docs=inputs();self.assertGreaterEqual(len(docs),2)
        original=deepcopy((p,e,docs));r=start(p,e);c0=r["checkpoint"]
        self.assertEqual(r["preflight"],joint(p,e))
        self.assertEqual(c0["sequence"],0);self.assertIsNone(c0["parent_checkpoint_fingerprint"])
        for i,d in enumerate(docs,1):
            old=deepcopy(r["checkpoint"]);r=append(r["checkpoint"],[d]);c=r["checkpoint"]
            self.assertEqual(c["sequence"],i);self.assertEqual(c["parent_checkpoint_fingerprint"],old["checkpoint_fingerprint"])
            self.assertEqual(r["preflight"],joint(p,e,docs[:i]))
            self.assertEqual(c["originals"],docs[:i]);self.assertNotIn("preflight",c)
            self.assertFalse(c["execution_authorized"]);self.assertFalse(c["receipt_authenticated"])
        self.assertEqual((p,e,docs),original)
        self.assertEqual(append(r["checkpoint"],docs),r)
        self.assertEqual(append(r["checkpoint"]),r)
        r["preflight"]["work_event_preflight"]["manifest"]["routes"][0]["receipts"][0]["data_base64"]="mutated"
        self.assertEqual(r["checkpoint"]["originals"],docs)

    def test_distinct_versions_and_native_unresolved_hold_survive_append(self):
        p,e,docs=inputs(same_digest=False);r=start(p,e)
        hold=r["preflight"]["address_version_holds"]
        self.assertEqual(len(hold),1)
        r=append(r["checkpoint"],docs)
        self.assertEqual(r["preflight"],joint(p,e,docs))
        self.assertEqual(r["preflight"]["status"],"HOLD_DISTINCT_ADDRESS_VERSIONS")
        self.assertEqual(len(r["preflight"]["address_version_holds"][0]["versions"]),2)
        self.assertTrue(r["preflight"]["missing_original_worklist"])

    def test_checkpoint_tampering_wrong_pin_and_noncanonical_scope_fail_closed(self):
        p,e,docs=inputs();r=start(p,e,docs[:1]);c=r["checkpoint"]
        with self.assertRaises(ValueError):append(c,docs[1:],expected="0"*64)
        for key,value in (("preflight_fingerprint","0"*64),("summary",{}),("origin","BAD"),
                          ("sequence",True),("parent_checkpoint_fingerprint","0"*64),
                          ("execution_authorized",True),("receipt_authenticated",True)):
            bad=deepcopy(c);bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):append(bad,[])
            # Even a re-pinned malformed artifact cannot bypass recomputed gates.
            bad["checkpoint_fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="checkpoint_fingerprint"})
            with self.subTest(repin=key),self.assertRaises(ValueError):append(bad,[])
        bad=deepcopy(c);bad["summary"]["unique_supplied_count"]=True
        bad["checkpoint_fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="checkpoint_fingerprint"})
        with self.assertRaises(ValueError):append(bad,[])
        bad=deepcopy(c);bad["plan_routes"][0]["resolution_sha256"]="0"*64
        bad["checkpoint_fingerprint"]=_gb1_digest({k:v for k,v in bad.items() if k!="checkpoint_fingerprint"})
        with self.assertRaises(ValueError):append(bad,[])

    def test_new_originals_validate_once_retained_exact_duplicates_no_op(self):
        import execution_workbench_gb1_recovery as core
        p,e,docs=inputs();c=start(p,e,docs[:1])["checkpoint"]
        with patch.object(core.base64,"b64decode",wraps=core.base64.b64decode) as decode:
            r=append(c,docs)
            self.assertEqual(decode.call_count,len(docs))
        self.assertEqual(r["preflight"],joint(p,e,docs))
        for new in ([docs[0],docs[0]],[dict(docs[0],data_base64="AAAA")],
                    [dict(docs[1],id="unrequested")],[dict(docs[1],data_base64="AAAA")]):
            with self.subTest(),self.assertRaises(ValueError):append(c,new)
        with patch.object(core,"MAX_TOTAL_BYTES",len(__import__("base64").b64decode(docs[0]["data_base64"]))):
            with self.assertRaises(ValueError):append(c,docs[1:])

    def test_cli_dispatch_and_byte_outputs_private_exclusive(self):
        p,e,docs=inputs();env=dict(operation="start_gb1_joint_receipt_checkpoint",plan_routes=p,
                                    work_event_routes=e,originals=docs[:1],origin="FIXTURE",as_of=AS_OF)
        r=dispatch(env);self.assertEqual(r,start(p,e,docs[:1]))
        cp=r["checkpoint"];delta=dict(operation="append_gb1_joint_receipt_checkpoint",checkpoint=cp,
                                     checkpoint_fingerprint=cp["checkpoint_fingerprint"],originals=docs[1:])
        self.assertEqual(dispatch(delta),append(cp,docs[1:]))
        baseline=dict(env,operation="prepare_gb1_joint_receipt_recovery_preflight")
        for cmd in (baseline,env,delta):
            with tempfile.TemporaryDirectory() as folder:
                src=Path(folder)/"in";dst=Path(folder)/"out"
                data=json.dumps(cmd).encode();src.write_bytes(data)
                args=[sys.executable,"execution_workbench_cli.py","--input",str(src),"--sha256",
                      hashlib.sha256(data).hexdigest(),"--output",str(dst)]
                first=subprocess.run(args,capture_output=True)
                self.assertEqual(first.returncode,0,first.stderr);self.assertEqual(stat.S_IMODE(dst.stat().st_mode),0o600)
                old=dst.read_bytes();self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
                self.assertEqual(dst.read_bytes(),old)
                self.assertNotEqual(subprocess.run(args+["--recovery-manifest-only"],capture_output=True).returncode,0)

if __name__=="__main__":unittest.main()
