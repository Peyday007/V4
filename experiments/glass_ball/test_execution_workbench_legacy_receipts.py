"""Standalone scope and ledger CLI publication: synthetic local-only cases."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from test_execution_workbench import request,scope
from test_execution_intake import ledger,raw,audit
from test_execution_workbench_atomic_receipt_cli import PATCHES as PRIVATE

ROOT=Path(__file__).resolve().parent
MIDWRITE="""
import os
from pathlib import Path
old_fdopen=os.fdopen
old_path_open=Path.open
class Partial:
    def __init__(self,h):self.h=h
    def __enter__(self):return self
    def __exit__(self,*args):return self.h.__exit__(*args)
    def write(self,data):
        self.h.write(data[:max(1,len(data)//2)]);self.h.flush();os.fsync(self.h.fileno());os._exit(47)
def fdopen(fd,mode,*a,**kw):
    h=old_fdopen(fd,mode,*a,**kw)
    return Partial(h) if mode=="wb" else h
def pathopen(p,mode="r",*a,**kw):
    h=old_path_open(p,mode,*a,**kw)
    return Partial(h) if mode in ("x","w","xb","wb") else h
os.fdopen=fdopen
Path.open=pathopen
"""
def instrument(mode):
    if mode=="normal":return ""
    if mode=="midwrite":return MIDWRITE
    return PRIVATE[mode].replace(", execution_workbench_cli as cli","").replace("cli.main()","")

def cases():
    yield "workbench","execution_workbench",request("Synthetic rental","Fixture buyer","Fixture rental"),None
    yield "scope","execution_intelligence",scope("Synthetic license","Fixture buyer","Fixture license"),None
    l=ledger()
    for d in l["investigations"]["dossiers"]["venue"]:
        d["frame"]=dict(business="Synthetic recurring service",customer="Fixture buyer",job="Fixture service",reached_by="Unknown")
    yield "ledger","execution_intelligence",l,audit(raw(l))

def invoke(root,name,case,mode="normal",parent=None,occupied=False):
    kind,mod,obj,gb1=case
    source=root/(name+".json");dest=root/(name+".out")
    data=raw(obj);source.write_bytes(data)
    if occupied:dest.write_bytes(b"retained independent original")
    if kind=="ledger":
        check=root/(name+"-gb1.json");ab=raw(gb1);check.write_bytes(ab)
        args=["--ledger",str(source),"--ledger-sha256",hashlib.sha256(data).hexdigest(),"--candidate","venue",
              "--gb1-result",str(check),"--gb1-sha256",hashlib.sha256(ab).hexdigest()]
    else:args=["--request" if kind=="workbench" else "--scope",str(source)]
    # Exact old module loaded with matching original dependency directory;
    # candidate uses the working directory. Inject failures only after imports.
    prelude="import os,sys; os.umask(0o022);"
    if parent:prelude+="sys.path.insert(0,"+repr(str(parent))+");"
    prelude+="import "+mod+" as cli\n"
    p=subprocess.run([sys.executable,"-c",prelude+instrument(mode)+"\ncli.main()",*args,"--output",str(dest)],
                     cwd=ROOT,capture_output=True,text=True,timeout=30)
    return p,dest,source

class LegacyReceipts(unittest.TestCase):
    def test_private_atomic_no_clobber_all_standalone_modes(self):
        for case in cases():
            with self.subTest(kind=case[0]),TemporaryDirectory() as tmp:
                root=Path(tmp)
                p,normal,source=invoke(root,"normal",case)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(normal.stat().st_mode&0o777,0o600)
                self.assertFalse(json.loads(normal.read_bytes())["execution_authorized"])
                p,out,_=invoke(root,"midwrite",case,"midwrite")
                self.assertEqual(p.returncode,47,p.stderr);self.assertFalse(out.exists())
                p,out,_=invoke(root,"occupied",case,occupied=True)
                self.assertNotEqual(p.returncode,0,p.stderr)
                self.assertEqual(out.read_bytes(),b"retained independent original")
                p,out,_=invoke(root,"retry",case);self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())
                self.assertEqual(source.read_bytes(),raw(case[2]))
    def test_postlink_race_and_sync_preserve_complete_or_original_bytes(self):
        for case in cases():
            with self.subTest(kind=case[0]),TemporaryDirectory() as tmp:
                root=Path(tmp);p,normal,_=invoke(root,"normal",case)
                self.assertEqual(p.returncode,0,p.stderr)
                p,out,_=invoke(root,"afterlink",case,"afterlink")
                self.assertEqual(p.returncode,48,p.stderr);self.assertEqual(out.read_bytes(),normal.read_bytes())
                p,out,_=invoke(root,"race",case,"race")
                self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(out.read_bytes(),b"independent competing receipt")
                p,out,_=invoke(root,"dirsync",case,"dirsync")
                self.assertNotEqual(p.returncode,0,p.stderr)
                self.assertIn("inspect exact output before retry",p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())
                self.assertEqual(out.stat().st_mode&0o777,0o600)

if __name__=="__main__":unittest.main()
