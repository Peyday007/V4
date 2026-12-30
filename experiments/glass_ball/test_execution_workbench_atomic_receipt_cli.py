"""Actual subprocess failures during private CLI receipt publication."""
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from execution_workbench_automation import rehearse_persisted
from test_execution_workbench_atomic_fixture_init import CASES,inputs
from test_execution_workbench_persisted_automation_cli import CLI,envelope,invoke


PATCHES={
    "midwrite": """
import os, execution_workbench_cli as cli
real_fdopen=os.fdopen
class Partial:
    def __init__(self,handle): self.h=handle
    def __enter__(self): return self
    def __exit__(self,*exc): return self.h.__exit__(*exc)
    def write(self,raw):
        self.h.write(raw[:len(raw)//2]); self.h.flush()
        os.fsync(self.h.fileno()); os._exit(47)
def partial(fd,mode,*a,**kw):
    handle=real_fdopen(fd,mode,*a,**kw)
    return Partial(handle) if mode=="wb" else handle
os.fdopen=partial
cli.main()
""",
    "afterlink": """
import os, execution_workbench_cli as cli
real_link=os.link
def crash(source,dest,*a,**kw):
    real_link(source,dest,*a,**kw); os._exit(48)
os.link=crash
cli.main()
""",
    "race": """
import os, execution_workbench_cli as cli
real_link=os.link
def race(source,dest,*a,**kw):
    with open(dest,"xb") as f: f.write(b"independent competing receipt")
    return real_link(source,dest,*a,**kw)
os.link=race
cli.main()
""",
    "dirsync": """
import os, stat, execution_workbench_cli as cli
real_fsync=os.fsync
def refuse(fd):
    if stat.S_ISDIR(os.fstat(fd).st_mode): raise OSError("injected receipt directory sync failure")
    return real_fsync(fd)
os.fsync=refuse
cli.main()
""",
}


def interrupted(root,name,command,mode):
    source=root/(name+".json"); output=root/(name+".out")
    raw=json.dumps(command).encode();source.write_bytes(raw)
    proc=subprocess.run([sys.executable,"-c",PATCHES[mode],"--input",str(source),
        "--sha256",hashlib.sha256(raw).hexdigest(),"--output",str(output)],cwd=CLI.parent,
        capture_output=True,text=True,timeout=30)
    return proc,output


class AtomicPrivateReceiptCLI(unittest.TestCase):
    def test_midwrite_abort_does_not_publish_partial_receipt(self):
        for case in CASES:
            with self.subTest(case=case[0]),TemporaryDirectory() as tmp:
                root=Path(tmp);journal=root/"state.sqlite";args,scenario=inputs(case)
                before=rehearse_persisted(journal,*args,dict(scenario,events=[]),initialize=True)
                append=envelope("append_automation_journal",journal,args,scenario=scenario)
                proc,output=interrupted(root,"midwrite",append,"midwrite")
                self.assertEqual(proc.returncode,47,proc.stderr)
                self.assertFalse(output.exists(),"partial private receipt must never become authoritative")
                verify=envelope("verify_automation_journal_transition",journal,args,scenario=scenario,
                    before_event_count=0,before_history_fingerprint=before["history_fingerprint"])
                proc,proof,out=invoke(root,"recover",verify)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(proof["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
                self.assertEqual(proof["reconstructed_receipt"]["new_recorded_events"],1)
                self.assertEqual(proof["verification_fixture_attempts"],0)
                self.assertEqual(out.stat().st_mode&0o777,0o600)

    def test_crash_after_receipt_link_leaves_complete_original_receipt(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);journal=root/"state.sqlite";args,scenario=inputs(CASES[0])
            before=rehearse_persisted(journal,*args,dict(scenario,events=[]),initialize=True)
            append=envelope("append_automation_journal",journal,args,scenario=scenario)
            proc,output=interrupted(root,"afterlink",append,"afterlink")
            self.assertEqual(proc.returncode,48,proc.stderr)
            original=json.loads(output.read_bytes())["result"]
            self.assertEqual(output.stat().st_mode&0o777,0o600)
            verify=envelope("verify_automation_journal_transition",journal,args,scenario=scenario,
                before_event_count=0,before_history_fingerprint=before["history_fingerprint"])
            proc,proof,_=invoke(root,"verify",verify)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(original,proof["reconstructed_receipt"])

    def test_competing_receipt_and_directory_sync_failure_preserve_state(self):
        for mode in ("race","dirsync"):
            with self.subTest(mode=mode),TemporaryDirectory() as tmp:
                root=Path(tmp);journal=root/"state.sqlite";args,scenario=inputs(CASES[1])
                before=rehearse_persisted(journal,*args,dict(scenario,events=[]),initialize=True)
                append=envelope("append_automation_journal",journal,args,scenario=scenario)
                proc,output=interrupted(root,mode,append,mode)
                self.assertEqual(proc.returncode,2,proc.stderr)
                self.assertIn("inspect exact journal",proc.stderr)
                if mode=="race":
                    self.assertEqual(output.read_bytes(),b"independent competing receipt")
                else:
                    self.assertEqual(json.loads(output.read_bytes())["result"]["new_recorded_events"],1)
                verify=envelope("verify_automation_journal_transition",journal,args,scenario=scenario,
                    before_event_count=0,before_history_fingerprint=before["history_fingerprint"])
                proc,proof,_=invoke(root,"verify",verify)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(proof["status"],"MATCHED_RETAINED_FIXTURE_TRANSITION")
                self.assertEqual(proof["verification_fixture_attempts"],0)


if __name__=="__main__":
    unittest.main()
