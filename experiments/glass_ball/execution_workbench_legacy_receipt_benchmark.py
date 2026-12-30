"""Exact-parent actual local legacy CLI interruption and confidentiality."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import median
from time import perf_counter
from test_execution_workbench_legacy_receipts import cases,invoke

PARENT="339223d0216665b608c7bdf6c162db959eeea528"
BLOBS={"execution_workbench_cli.py":"a74c8f08e9647fd73053c62df9b296b12a98db37",
       "execution_workbench.py":"417a945fd9ba6bd77238fdce6e8056ca46180f58",
       "execution_intelligence.py":"f35ea15b7c1ebd22cf1957736eb6776ebd86dd17"}

def benchmark(parent):
    for name,pin in BLOBS.items():
        data=(Path(parent)/name).read_bytes()
        assert hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()==pin
    rows=[]
    for case in cases():
        with TemporaryDirectory() as tmp:
            root=Path(tmp);measured={};exact={}
            for label,base in (("baseline",parent),("candidate",None)):
                times=[]
                for n in range(3):
                    t=perf_counter();p,out,source=invoke(root,label+"-normal-"+str(n),case,parent=base)
                    times.append((perf_counter()-t)*1000);assert p.returncode==0,p.stderr
                    if n==0:exact[label]=out.read_bytes();mode=out.stat().st_mode&0o777
                    else:assert out.read_bytes()==exact[label]
                p,interrupted,_=invoke(root,label+"-midwrite",case,"midwrite",parent=base)
                assert p.returncode==47,p.stderr
                visible=interrupted.exists()
                partial=interrupted.stat().st_size if visible else 0
                if visible:assert 0<partial<len(exact[label])
                p,existing,_=invoke(root,label+"-occupied",case,parent=base,occupied=True)
                preserved=existing.read_bytes()==b"retained independent original"
                if preserved:assert p.returncode!=0,p.stderr
                else:assert p.returncode==0 and existing.read_bytes()==exact[label]
                measured[label]=dict(receipt_mode=oct(mode),owner_private=mode==0o600,visible_partial=visible,
                    partial_bytes=partial,existing_output_preserved=preserved,median_normal_ms=round(median(times),3))
            assert exact["baseline"]==exact["candidate"]
            assert measured["candidate"]["owner_private"] and not measured["candidate"]["visible_partial"]
            assert measured["candidate"]["existing_output_preserved"]
            rows.append(dict(mode=case[0],baseline=measured["baseline"],candidate=measured["candidate"],
                normal_bytes_exact=True,normal_receipt_sha256=hashlib.sha256(exact["candidate"]).hexdigest(),
                output_bytes=len(exact["candidate"]),external_actions=0))
    return dict(protocol="goal5_offline_legacy_cli_receipt_publication_v1",baseline_commit=PARENT,baseline_blobs=BLOBS,
        cases=len(rows),baseline_owner_private=sum(x["baseline"]["owner_private"] for x in rows),
        candidate_owner_private=sum(x["candidate"]["owner_private"] for x in rows),
        baseline_visible_partial=sum(x["baseline"]["visible_partial"] for x in rows),
        candidate_visible_partial=sum(x["candidate"]["visible_partial"] for x in rows),
        baseline_existing_output_preserved=sum(x["baseline"]["existing_output_preserved"] for x in rows),
        candidate_existing_output_preserved=sum(x["candidate"]["existing_output_preserved"] for x in rows),
        normal_receipt_bytes_exact=sum(x["normal_bytes_exact"] for x in rows),
        median_baseline_normal_ms=round(median(x["baseline"]["median_normal_ms"] for x in rows),3),
        median_candidate_normal_ms=round(median(x["candidate"]["median_normal_ms"] for x in rows),3),
        limitation="Actual local subprocess interruption, synthetic source and scope material only. No market outcome, actual receipts, independent commercial superiority, or external research time measured.",rows=rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("parent_directory");a=p.parse_args()
    print(json.dumps(benchmark(a.parent_directory),indent=2))
