"""Historical retained evidence/dry-run local fixture receipt boundary only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from test_execution_intake import raw,ledger
from test_execution_evidence import alternative,question
import test_execution_dry_run as historical_fixture
from execution_evidence import prepare_review
from test_execution_workbench_legacy_receipts import instrument

ROOT=Path(__file__).resolve().parent
AT="2026-12-26T00:00:00Z"

def cases():
    # Explicit synthetic scopes, no live candidate or external action.
    for mode,family in (("evidence","Synthetic service"),("evidence_review","Synthetic license"),("dry_prepare","Synthetic rental")):
        l=ledger()
        for d in l["investigations"]["dossiers"]["venue"]:
            d["frame"]=dict(business=family,customer="Fixture buyer",job="Fixture offer",reached_by="Unknown")
        b=raw(l);pin=hashlib.sha256(b).hexdigest()
        alts=[dict(alternative("old","prior.example"),buyer="Fixture buyer",offer="Fixture offer"),
              dict(alternative("new","new.example"),buyer="Fixture buyer",offer="Fixture offer")]
        qs=[question("old_access","old","permissions"),question("new_access","new","permissions")]
        c=dict(alternatives=alts,questions=qs)
        if mode!="evidence":
            req=prepare_review(b,"venue",expected_ledger_sha256=pin,alternatives=alts,questions=qs)
            c["review"]=dict(request_fingerprint=req["request_fingerprint"],reviewed_at="2026-12-25T23:00:00Z",decisions=[])
        yield mode,b,c

def invoke(root,name,case,mode="normal",parent=None,occupied=False,journal=None,scenario=None,initialize=False,output=None):
    kind,b,c=case;module="execution_dry_run" if kind.startswith("dry") else "execution_evidence"
    source=root/(name+"-ledger.json");casefile=root/(name+"-case.json");dest=output or root/(name+".out")
    source.write_bytes(b);casefile.write_bytes(raw(c))
    if occupied:dest.write_bytes(b"retained independent original")
    args=["--ledger",str(source),"--ledger-sha256",hashlib.sha256(b).hexdigest(),"--candidate","venue",
          "--case",str(casefile),"--as-of",AT,"--output",str(dest)]
    if scenario is not None:
        f=root/(name+"-fixture.json");f.write_bytes(raw(scenario));args+=["--fixture",str(f)]
    if journal is not None:args+=["--fixture-state",str(journal)]
    if initialize:args+=["--initialize-fixture-state"]
    prelude="import os,sys; os.umask(0o022);"
    if parent:prelude+="sys.path.insert(0,"+repr(str(parent))+");"
    prelude+="import "+module+" as cli\n"
    p=subprocess.run([sys.executable,"-c",prelude+instrument(mode)+"\ncli.main()",*args],cwd=ROOT,capture_output=True,text=True,timeout=30)
    return p,dest

class RetainedReceiptCLI(unittest.TestCase):
    def test_all_retained_diagnostic_modes_private_complete_and_no_clobber(self):
        for case in cases():
            with self.subTest(mode=case[0]),TemporaryDirectory() as tmp:
                root=Path(tmp);p,normal=invoke(root,"normal",case);self.assertEqual(p.returncode,0,p.stderr)
                self.assertEqual(normal.stat().st_mode&0o777,0o600)
                self.assertFalse(json.loads(p.stdout)["execution_authorized"]);self.assertFalse(json.loads(normal.read_bytes()).get("execution_authorized",False))
                p,out=invoke(root,"midwrite",case,"midwrite")
                self.assertEqual(p.returncode,47,p.stderr);self.assertFalse(out.exists())
                p,out=invoke(root,"occupied",case,occupied=True)
                self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(out.read_bytes(),b"retained independent original")
                p,out=invoke(root,"afterlink",case,"afterlink")
                self.assertEqual(p.returncode,48,p.stderr);self.assertEqual(out.read_bytes(),normal.read_bytes())
                p,out=invoke(root,"race",case,"race")
                self.assertNotEqual(p.returncode,0,p.stderr);self.assertEqual(out.read_bytes(),b"independent competing receipt")
                p,out=invoke(root,"dirsync",case,"dirsync")
                self.assertNotEqual(p.returncode,0,p.stderr);self.assertIn("inspect exact output before retry",p.stderr)
                self.assertEqual(out.read_bytes(),normal.read_bytes())

    def test_legacy_fixture_journal_preflight_and_interrupted_write_readback(self):
        # Existing historical synthetic fixture only; no business transport.
        fx=historical_fixture.ReferralDryRun();fx.setUp();p=fx.plan()
        case=("dry_persisted",fx.b,fx.case)
        empty=dict(protocol="goal5_referral_fixture_v1",blueprint_fingerprint=p["blueprint_fingerprint"],events=[])
        batch=dict(empty,events=[fx.event(1)])
        with TemporaryDirectory() as tmp:
            root=Path(tmp);journal=root/"state.sqlite"
            proc,out=invoke(root,"initialize",case,journal=journal,scenario=empty,initialize=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            before=journal.read_bytes()
            # Known path failures must happen before committing a new fixture event.
            broken=root/"broken.out";broken.symlink_to(root/"nonexistent")
            for target in (broken,root/"missing"/"out",Path(str(journal)+"-wal"),Path(str(journal)+"-journal"),Path(str(journal)+"-shm")):
                proc,_=invoke(root,"blocked",case,journal=journal,scenario=batch,output=target)
                self.assertNotEqual(proc.returncode,0,proc.stderr)
                self.assertEqual(journal.read_bytes(),before)
                self.assertFalse(target.exists())
            proc,crashed=invoke(root,"crash",case,"midwrite",journal=journal,scenario=batch)
            self.assertEqual(proc.returncode,47,proc.stderr);self.assertFalse(crashed.exists())
            proc,out=invoke(root,"readback",case,journal=journal,scenario=empty)
            self.assertEqual(proc.returncode,0,proc.stderr);receipt=json.loads(out.read_bytes())
            self.assertEqual(receipt["recorded_event_count"],1)
            self.assertEqual(receipt["new_fixture_attempts"],0);self.assertEqual(receipt["external_effects"],0)
            self.assertFalse(receipt["execution_authorized"])
            proc,out=invoke(root,"replay",case,journal=journal,scenario=batch)
            self.assertEqual(proc.returncode,0,proc.stderr)
            replay=json.loads(out.read_bytes())
            self.assertEqual(replay["new_fixture_attempts"],0);self.assertEqual(replay["recorded_event_count"],1)

if __name__=="__main__":unittest.main()
