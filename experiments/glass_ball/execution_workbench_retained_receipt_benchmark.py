"""Final historical CLI publication benchmark, no real commercial transport."""
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from statistics import median
from time import perf_counter
from test_execution_workbench_retained_cli_receipts import cases,invoke
import test_execution_dry_run as historical_fixture

PARENT="9a722a50422db671e861b37f2371528774832a07"
BLOBS={"execution_evidence.py":"3247ec385288e02b0e047b17bd072fba7bf4728a",
       "execution_dry_run.py":"bc17c8a9410d43a082175c19fbc4f69660a84945"}

def benchmark(parent):
    for name,pin in BLOBS.items():
        b=(Path(parent)/name).read_bytes()
        assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==pin
    rows=[]
    for case in cases():
        with TemporaryDirectory() as tmp:
            root=Path(tmp);measured={};exact={}
            for label,base in (("baseline",parent),("candidate",None)):
                times=[]
                for i in range(3):
                    t=perf_counter();p,out=invoke(root,label+"-normal-"+str(i),case,parent=base)
                    times.append((perf_counter()-t)*1000);assert p.returncode==0,p.stderr
                    if i==0:exact[label]=out.read_bytes();mode=out.stat().st_mode&0o777
                    else:assert exact[label]==out.read_bytes()
                p,out=invoke(root,label+"-midwrite",case,"midwrite",parent=base);assert p.returncode==47,p.stderr
                visible=out.exists();partial_bytes=out.stat().st_size if visible else 0
                if visible:assert 0<partial_bytes<len(exact[label])
                p,out=invoke(root,label+"-occupied",case,parent=base,occupied=True)
                preserved=out.read_bytes()==b"retained independent original"
                if preserved:assert p.returncode!=0,p.stderr
                else:assert p.returncode==0 and out.read_bytes()==exact[label]
                measured[label]=dict(receipt_mode=oct(mode),owner_private=mode==0o600,visible_partial=visible,
                    partial_bytes=partial_bytes,existing_output_preserved=preserved,median_normal_ms=round(median(times),3))
            assert exact["baseline"]==exact["candidate"]
            assert measured["candidate"]["owner_private"] and not measured["candidate"]["visible_partial"] and measured["candidate"]["existing_output_preserved"]
            rows.append(dict(mode=case[0],baseline=measured["baseline"],candidate=measured["candidate"],
                exact_normal_bytes=True,normal_receipt_sha256=hashlib.sha256(exact["candidate"]).hexdigest(),output_bytes=len(exact["candidate"])))
    fx=historical_fixture.ReferralDryRun();fx.setUp();plan=fx.plan()
    case=("dry_persisted",fx.b,fx.case)
    empty=dict(protocol="goal5_referral_fixture_v1",blueprint_fingerprint=plan["blueprint_fingerprint"],events=[])
    batch=dict(empty,events=[fx.event(1)]);known_failure={}
    for label,base in (("baseline",parent),("candidate",None)):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);journal=root/"state.sqlite"
            p,_=invoke(root,"init",case,journal=journal,scenario=empty,initialize=True,parent=base);assert p.returncode==0,p.stderr
            broken=root/"broken.out";broken.symlink_to(root/"absent")
            p,_=invoke(root,"known-invalid-output",case,journal=journal,scenario=batch,output=broken,parent=base)
            assert p.returncode!=0 and not broken.exists()
            with sqlite3.connect(journal.resolve().as_uri()+"?mode=ro",uri=True) as conn:
                count=conn.execute("SELECT event_count FROM fixture_meta").fetchone()[0]
            known_failure[label]=dict(returncode=p.returncode,committed_synthetic_events=count)
    assert known_failure["baseline"]["committed_synthetic_events"]==1
    assert known_failure["candidate"]["committed_synthetic_events"]==0
    return dict(protocol="goal5_offline_retained_cli_receipt_publication_v1",baseline_commit=PARENT,baseline_blobs=BLOBS,
        cases=len(rows),baseline_private=sum(x["baseline"]["owner_private"] for x in rows),
        candidate_private=sum(x["candidate"]["owner_private"] for x in rows),
        baseline_visible_partial=sum(x["baseline"]["visible_partial"] for x in rows),candidate_visible_partial=sum(x["candidate"]["visible_partial"] for x in rows),
        baseline_existing_output_preserved=sum(x["baseline"]["existing_output_preserved"] for x in rows),candidate_existing_output_preserved=sum(x["candidate"]["existing_output_preserved"] for x in rows),
        exact_normal_bytes=sum(x["exact_normal_bytes"] for x in rows),
        median_baseline_normal_ms=round(median(x["baseline"]["median_normal_ms"] for x in rows),3),
        median_candidate_normal_ms=round(median(x["candidate"]["median_normal_ms"] for x in rows),3),
        known_invalid_output_fixture_journal=known_failure,external_actions=0,
        limitation="Actual local process/filesystem and synthetic-only journal controls. No actual provider, source authentication, external research time or commercial outcome.",rows=rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("parent_dir");a=p.parse_args()
    print(json.dumps(benchmark(a.parent_dir),indent=2))
