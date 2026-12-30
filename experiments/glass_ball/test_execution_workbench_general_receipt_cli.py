"""Controlled general CLI receipt confidentiality and interruption recovery."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from execution_workbench import build
from test_execution_workbench import request
from test_execution_workbench_incomplete_ready import origin,OPTIONS as QUERY_OPTIONS
from test_execution_workbench_atomic_receipt_cli import PATCHES as PRIVATE_PATCHES

ROOT=Path(__file__).resolve().parent
# Exercise the previous direct writer as well as the existing atomic publisher.
# Abort after a real half-write to whichever destination is used.
MIDWRITE=PRIVATE_PATCHES["midwrite"].replace("cli.main()",'''
from pathlib import Path
real_open=Path.open
def open_path(path,mode="r",*a,**kw):
    h=real_open(path,mode,*a,**kw)
    return Partial(h) if mode=="xb" else h
Path.open=open_path
cli.main()
''')
PATCHES=dict(PRIVATE_PATCHES,midwrite=MIDWRITE,normal="import execution_workbench_cli as cli; cli.main()")

def cases():
    q=request("Synthetic rental","Fixture buyer","Fixture rental")
    yield "build",dict(operation="build",request=q)
    q=request("Synthetic service","Fixture buyer","Fixture service")
    task=build(q)["next_tasks"][0]
    yield "prepare",dict(operation="prepare",request=q,directives=[dict(task_id=task["task_id"],alternative=None,urls=["https://fixture.example/terms"])])
    q,waves,_,_,r,_=origin("Synthetic license","permissions","error")
    yield "prepare_query_progress",dict(operation="prepare_query_progress",request=q,waves=waves,prior_rounds=[r],options=QUERY_OPTIONS)

def invoke(root,name,command,mode="normal",parent_path=None):
    source=root/(name+".json");dst=root/(name+".out")
    raw=json.dumps(command).encode();source.write_bytes(raw)
    script=PATCHES[mode]
    # Compare the exact earlier CLI module, using the same dependencies and input.
    if parent_path:
        script=script.replace("import execution_workbench_cli as cli","import cli_parent as cli").replace("import os, execution_workbench_cli as cli","import os, cli_parent as cli").replace("import os, stat, execution_workbench_cli as cli","import os, stat, cli_parent as cli")
        prelude=("import sys, importlib.util; spec=importlib.util.spec_from_file_location('cli_parent',"+repr(str(parent_path))+"); "
                 "module=importlib.util.module_from_spec(spec); sys.modules['cli_parent']=module; spec.loader.exec_module(module)\n")
    else:prelude=""
    p=subprocess.run([sys.executable,"-c","import os; os.umask(0o022)\n"+prelude+script,"--input",str(source),
        "--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(dst)],cwd=ROOT,
        capture_output=True,text=True,timeout=30)
    return p,dst

class GeneralReceiptCLI(unittest.TestCase):
    def test_every_scoped_general_receipt_is_private_and_midwrite_never_publishes(self):
        for name,command in cases():
            with self.subTest(operation=name),TemporaryDirectory() as tmp:
                root=Path(tmp)
                p,normal=invoke(root,name+"-normal",command)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(normal.stat().st_mode&0o777,0o600)
                receipt=json.loads(normal.read_bytes())
                self.assertEqual(receipt["operation"],name)
                self.assertFalse(receipt["result"]["execution_authorized"])
                p,out=invoke(root,name+"-crash",command,"midwrite")
                self.assertEqual(p.returncode,47,p.stderr)
                self.assertFalse(out.exists(),"interrupted output must never become a partial receipt")
                p,out=invoke(root,name+"-retry",command)
                self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(normal.read_bytes(),out.read_bytes())

    def test_postlink_race_and_sync_failure_keep_original_bytes(self):
        for name,command in cases():
            with self.subTest(operation=name),TemporaryDirectory() as tmp:
                root=Path(tmp)
                p,normal=invoke(root,"normal",command);self.assertEqual(p.returncode,0,p.stderr)
                p,out=invoke(root,"afterlink",command,"afterlink")
                self.assertEqual(p.returncode,48,p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())
                self.assertEqual(out.stat().st_mode&0o777,0o600)
                p,out=invoke(root,"race",command,"race")
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertEqual(out.read_bytes(),b"independent competing receipt")
                p,out=invoke(root,"dirsync",command,"dirsync")
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertIn("inspect exact output before retry",p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())
                self.assertEqual(out.stat().st_mode&0o777,0o600)

if __name__=="__main__":unittest.main()
