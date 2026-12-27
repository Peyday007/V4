"""Caller-local recovery carrier output, no original access or network calls."""
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from test_execution_workbench_gb1_work_event_recovery import route,pool
from test_execution_workbench_gb1_work_events import fixtures,AT

CLI=Path(__file__).with_name("execution_workbench_cli.py")

def envelope(c):
    return dict(operation="prepare_gb1_work_event_receipt_recovery_manifest",origin="FIXTURE",as_of=AT,
                routes=[route(c)],originals=pool([c]))

def call(root,e,*,direct=False,out=None,digest=None):
    root=Path(root);src=root/"input";dest=out or root/"result"
    raw=json.dumps(e,ensure_ascii=False,allow_nan=False).encode();src.write_bytes(raw)
    return subprocess.run([sys.executable,str(CLI),"--input",str(src),"--sha256",
       digest or hashlib.sha256(raw).hexdigest(),"--output",str(dest)]+(["--recovery-manifest-only"] if direct else []),
       capture_output=True,text=True)

class RecoveryCarrier(unittest.TestCase):
    def test_exact_direct_carrier_and_private_wrapper(self):
        for c in fixtures():
            if c["manual"] is None:continue
            with self.subTest(label=c["label"]),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);e=envelope(c);direct=root/"direct";wrapper=root/"wrapper"
                r=call(root,e,direct=True,out=direct)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(json.loads(direct.read_text()),c["manual"])
                self.assertEqual(stat.S_IMODE(direct.stat().st_mode)&0o077,0)
                r=call(root,e,out=wrapper)
                self.assertEqual(r.returncode,0,r.stderr)
                self.assertEqual(json.loads(wrapper.read_text())["result"]["manifest"],c["manual"])
                self.assertEqual(stat.S_IMODE(wrapper.stat().st_mode)&0o077,0)

    def test_existing_protected_recovery_carrier(self):
        from test_execution_workbench_gb1_receipt_recovery import fixtures as protected,raw
        c=protected()[0];w,ws=raw(c["wrapper"]);r,rs=raw(c["initial"])
        e=dict(operation="prepare_gb1_receipt_recovery_manifest",origin="FIXTURE",as_of="2026-12-26T00:00:00Z",
            routes=[dict(protected_request_json=w.decode(),protected_request_sha256=ws,resolution_json=r.decode(),resolution_sha256=rs)],
            originals=c["manifest"]["routes"][0]["receipts"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);result=call(root,e,direct=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads((root/"result").read_text()),c["manifest"])
            self.assertEqual(stat.S_IMODE((root/"result").stat().st_mode)&0o077,0)
            (root/"result").unlink()
            result=call(root,e)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads((root/"result").read_text())["result"]["manifest"],c["manifest"])
            self.assertEqual(stat.S_IMODE((root/"result").stat().st_mode)&0o077,0)

    def test_no_overwrite_no_invalid_or_unrelated_export(self):
        cs=fixtures()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/"result";e=envelope(cs[0])
            out.write_text("unchanged")
            self.assertNotEqual(call(root,e,direct=True).returncode,0)
            self.assertEqual(out.read_text(),"unchanged")
            out.unlink();target=root/"target";target.write_text("unchanged")
            out.symlink_to(target)
            self.assertNotEqual(call(root,e,direct=True).returncode,0)
            self.assertEqual(target.read_text(),"unchanged")
            out.unlink()
            self.assertNotEqual(call(root,e,direct=True,digest="0"*64).returncode,0)
            self.assertFalse(out.exists())
            self.assertNotEqual(call(root,dict(operation="unknown"),direct=True).returncode,0)
            self.assertFalse(out.exists())
            c=next(c for c in cs if c["label"]=="no_claims")
            self.assertNotEqual(call(root,envelope(c),direct=True).returncode,0)
            self.assertFalse(out.exists())

if __name__=="__main__":unittest.main()
