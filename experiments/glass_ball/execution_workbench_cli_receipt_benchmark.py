"""Local subprocess receipt privacy/interruption check against exact parent."""
import hashlib
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from test_execution_workbench_general_receipt_cli import cases,invoke

PARENT="b12ec48acb5afc81e50045581143390a95a6220f"
BLOB="1af5fcfdefc28aeace23d76dae80251dfd1ca18b"

def benchmark(path):
    data=Path(path).read_bytes()
    if hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()!=BLOB:
        raise ValueError("exact baseline CLI blob required")
    rows=[]
    for name,command in cases():
        with TemporaryDirectory() as tmp:
            root=Path(tmp);measure={};raw={}
            for label,parent in (("baseline",path),("candidate",None)):
                elapsed=[]
                for n in range(3):
                    t=perf_counter();p,out=invoke(root,f"{label}-normal-{n}",command,parent_path=parent)
                    elapsed.append((perf_counter()-t)*1000)
                    assert p.returncode==0,p.stderr
                    if n==0:
                        raw[label]=out.read_bytes()
                        mode=out.stat().st_mode&0o777
                    else:assert raw[label]==out.read_bytes()
                p,crash=invoke(root,label+"-midwrite",command,"midwrite",parent_path=parent)
                assert p.returncode==47,p.stderr
                partial=crash.exists()
                if partial:assert 0<crash.stat().st_size<len(raw[label])
                existing=root/(label+"-occupied.out");existing.write_bytes(b"retained independent original")
                p,out=invoke(root,label+"-occupied",command,parent_path=parent)
                assert p.returncode==2,p.stderr
                assert out.read_bytes()==b"retained independent original"
                measure[label]=dict(receipt_mode=oct(mode),owner_private=mode==0o600,
                    midwrite_visible_partial=partial,existing_output_preserved=True,median_normal_ms=round(median(elapsed),3))
            assert raw["baseline"]==raw["candidate"]
            assert not measure["baseline"]["owner_private"] and measure["baseline"]["midwrite_visible_partial"]
            assert measure["candidate"]["owner_private"] and not measure["candidate"]["midwrite_visible_partial"]
            rows.append(dict(operation=name,baseline=measure["baseline"],candidate=measure["candidate"],
                exact_normal_receipt_bytes=True,normal_receipt_sha256=hashlib.sha256(raw["candidate"]).hexdigest(),
                output_bytes=len(raw["candidate"]),external_actions=0))
    return dict(protocol="goal5_offline_cli_receipt_privacy_atomicity_v1",baseline_commit=PARENT,baseline_blob=BLOB,
        cases=len(rows),baseline_private=sum(r["baseline"]["owner_private"] for r in rows),
        candidate_private=sum(r["candidate"]["owner_private"] for r in rows),
        baseline_midwrite_partial=sum(r["baseline"]["midwrite_visible_partial"] for r in rows),
        candidate_midwrite_partial=sum(r["candidate"]["midwrite_visible_partial"] for r in rows),
        exact_normal_byte_parity=sum(r["exact_normal_receipt_bytes"] for r in rows),
        baseline_existing_output_preserved=sum(r["baseline"]["existing_output_preserved"] for r in rows),
        candidate_existing_output_preserved=sum(r["candidate"]["existing_output_preserved"] for r in rows),
        median_baseline_normal_ms=round(median(r["baseline"]["median_normal_ms"] for r in rows),3),
        median_candidate_normal_ms=round(median(r["candidate"]["median_normal_ms"] for r in rows),3),
        limitation="Synthetic scopes, local actual subprocess filesystem interruption only. No external storage, source truth, commercial cash outcome, or demonstrated real-world research savings.",rows=rows)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("parent_cli");a=p.parse_args()
    print(json.dumps(benchmark(a.parent_cli),indent=2))
