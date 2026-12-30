"""Private exact checkpoint file workflow, controlled fixtures only."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from execution_workbench_gb1_resolution import _canonical
from test_execution_workbench_gb1_joint_receipt_checkpoint import inputs,start,append
from test_execution_workbench_gb1_joint_receipt_export import export

def sha(raw):return hashlib.sha256(raw).hexdigest()

def command(folder,name,envelope,*flags):
    src=Path(folder)/(name+".input");dst=Path(folder)/(name+".out")
    raw=_canonical(envelope);src.write_bytes(raw);src.chmod(0o600)
    args=[sys.executable,"execution_workbench_cli.py","--input",str(src),"--sha256",
          sha(raw),"--output",str(dst),*map(str,flags)]
    return subprocess.run(args,capture_output=True,timeout=10),dst

def carrier(folder,cp):
    path=Path(folder)/"checkpoint.json";raw=_canonical(cp)
    path.write_bytes(raw);path.chmod(0o600);return path,sha(raw)

def attach(path,pin):return ("--checkpoint-file",path,"--checkpoint-sha256",pin)

def start_env(p,e,docs):
    return dict(operation="start_gb1_joint_receipt_checkpoint",plan_routes=p,work_event_routes=e,
                originals=docs,origin="FIXTURE",as_of=AS_OF)
# Use the fixture's exact pinned date rather than inventing one.
from test_execution_workbench_gb1_joint_receipt_recovery import AS_OF

class JointReceiptFileCliTests(unittest.TestCase):
    def test_real_cli_start_append_export_without_embedding_retained_bytes(self):
        p,e,docs=inputs();initial=start(p,e,docs[:1]);env=start_env(p,e,docs[:1])
        with tempfile.TemporaryDirectory() as folder:
            r,path=command(folder,"start",env,"--checkpoint-only")
            self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(path.read_bytes(),_canonical(initial["checkpoint"]))
            self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
            cp=json.loads(path.read_bytes());pin=sha(path.read_bytes())
            delta=dict(operation="append_gb1_joint_receipt_checkpoint",checkpoint_fingerprint=cp["checkpoint_fingerprint"],
                       originals=docs[1:])
            expected=append(cp,docs[1:])
            r,next_path=command(folder,"delta",delta,*attach(path,pin),"--checkpoint-only")
            self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(next_path.read_bytes(),_canonical(expected["checkpoint"]))
            self.assertEqual(stat.S_IMODE(next_path.stat().st_mode),0o600)
            self.assertEqual(path.read_bytes(),_canonical(initial["checkpoint"]))
            self.assertLess(len(_canonical(delta)),len(_canonical(dict(delta,checkpoint=cp))))
            r,_=command(folder,"delta",delta,*attach(path,pin),"--checkpoint-only")
            self.assertNotEqual(r.returncode,0);self.assertEqual(next_path.read_bytes(),_canonical(expected["checkpoint"]))
            for family in ("PLAN_REVIEW","WORK_EVENT"):
                next_cp=expected["checkpoint"];expected_export=export(next_cp,family)
                selection=dict(operation="export_gb1_joint_receipt_checkpoint_manifest",
                               checkpoint_fingerprint=next_cp["checkpoint_fingerprint"],family=family)
                kwargs=attach(next_path,sha(next_path.read_bytes()))
                r,wrapped=command(folder,"wrapped"+family,selection,*kwargs)
                self.assertEqual(r.returncode,0,r.stderr)
                wrapper=json.loads(wrapped.read_bytes())
                self.assertEqual(wrapper["attached_checkpoint_file_sha256"],sha(next_path.read_bytes()))
                self.assertEqual(wrapper["result"],expected_export)
                self.assertEqual(stat.S_IMODE(wrapped.stat().st_mode),0o600)
                r,raw=command(folder,"raw"+family,selection,*kwargs,"--recovery-manifest-only")
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(raw.read_bytes(),_canonical(expected_export["manifest"]))
                self.assertEqual(stat.S_IMODE(raw.stat().st_mode),0o600)

    def test_mismatched_file_digest_internal_pin_and_embedded_conflict_refused(self):
        p,e,docs=inputs();cp=start(p,e,docs[:1])["checkpoint"]
        delta=dict(operation="append_gb1_joint_receipt_checkpoint",checkpoint_fingerprint=cp["checkpoint_fingerprint"],originals=docs[1:])
        with tempfile.TemporaryDirectory() as folder:
            path,pin=carrier(folder,cp)
            for name,envelope,flags in [
                ("badfilepin",delta,attach(path,"0"*64)),
                ("badinternal",dict(delta,checkpoint_fingerprint="0"*64),attach(path,pin)),
                ("embed",dict(delta,checkpoint=cp),attach(path,pin)),
                ("onlypath",delta,("--checkpoint-file",path)),
                ("onlypin",delta,("--checkpoint-sha256",pin)),
                ("wrongop",dict(operation="unpack"),attach(path,pin)),
                ("bothoutputs",delta,(*attach(path,pin),"--checkpoint-only","--recovery-manifest-only"))]:
                r,out=command(folder,name,envelope,*flags)
                self.assertNotEqual(r.returncode,0,name);self.assertFalse(out.exists())
            tampered=deepcopy(cp);tampered["summary"]["unique_supplied_count"]=0
            path.write_bytes(_canonical(tampered))
            r,out=command(folder,"tamper",delta,*attach(path,sha(path.read_bytes())))
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists())

    def test_private_regular_canonical_file_required(self):
        p,e,docs=inputs();cp=start(p,e,docs[:1])["checkpoint"]
        delta=dict(operation="append_gb1_joint_receipt_checkpoint",checkpoint_fingerprint=cp["checkpoint_fingerprint"],originals=[])
        with tempfile.TemporaryDirectory() as folder:
            path,pin=carrier(folder,cp);link=Path(folder)/"link";link.symlink_to(path)
            r,out=command(folder,"link",delta,*attach(link,pin))
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists())
            path.chmod(0o644);r,out=command(folder,"public",delta,*attach(path,pin))
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists());path.chmod(0o600)
            fifo=Path(folder)/"fifo";os.mkfifo(fifo,0o600)
            r,out=command(folder,"fifo",delta,*attach(fifo,pin))
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists())
            noncanonical=json.dumps(cp,indent=2).encode();path.write_bytes(noncanonical)
            r,out=command(folder,"noncanonical",delta,*attach(path,sha(noncanonical)))
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists())

    def test_file_bound_and_distinct_version_raw_gate(self):
        from execution_workbench_cli import _load_local_joint_checkpoint_file
        import execution_workbench_gb1_recovery as core
        p,e,docs=inputs(same_digest=False);cp=start(p,e,docs)["checkpoint"]
        with tempfile.TemporaryDirectory() as folder:
            path,pin=carrier(folder,cp)
            with patch.object(core,"MAX_MANIFEST_BYTES",1):
                with self.assertRaises(ValueError):_load_local_joint_checkpoint_file(path,pin)
            selection=dict(operation="export_gb1_joint_receipt_checkpoint_manifest",
                           checkpoint_fingerprint=cp["checkpoint_fingerprint"],family="WORK_EVENT")
            r,out=command(folder,"held",selection,*attach(path,pin),"--recovery-manifest-only")
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists())
            r,out=command(folder,"diagnostic",selection,*attach(path,pin))
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(json.loads(out.read_bytes())["result"],export(cp,"WORK_EVENT"))
            r,out=command(folder,"badonly",selection,*attach(path,pin),"--checkpoint-only")
            self.assertNotEqual(r.returncode,0);self.assertFalse(out.exists())

if __name__=="__main__":unittest.main()
