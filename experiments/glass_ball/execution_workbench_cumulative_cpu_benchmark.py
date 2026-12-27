"""Paired offline fixture timings against exact parent source; no live research.

Pass a local parent snapshot with the same test harness/fixtures; verify the five
changed production blobs before replay. CPU excludes interpreter startup/import
and includes fixture construction and call-count instrumentation. Wall time
includes only replay; neither metric is a network or commercial throughput claim.
"""
import argparse
import hashlib
import importlib
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

PARENT="4e8876e50afae0d9b766454f7940c66d07775f60"
PARENT_BLOBS={
    "execution_workbench_priority_round.py":"eda6ddd51c83c99fb6dbad6c024be5c184eadeff",
    "execution_workbench_tools.py":"1feaf2eedc3e608151e6ab1958c7d1226303a560",
    "execution_workbench_continuation.py":"efdcf031073da0a9eb90e37b5c07398fd42ce597",
    "execution_workbench_gb1.py":"353eab3669207c797281378642c1d142a79a65cb",
    "execution_workbench_gb1_resolution.py":"0d944b7813ebf400b36af8502fc0b181ce35e01d",
}
MODULES=("test_execution_workbench_priority_dispatch_projection","test_execution_workbench_projected_workbench",
         "test_execution_workbench_projected_consumers","test_execution_workbench_gb1_history_handoff",
         "test_execution_workbench_resolution_handoff")
COUNTS=(40,30,44,72,25)
def blob(p):
    data=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()

def replay(directory):
    sys.path.insert(0,str(directory))
    modules=[importlib.import_module(n) for n in MODULES]
    cpu=time.process_time();wall=time.perf_counter()
    results=[m.replay() for m in modules]
    wall=time.perf_counter()-wall;cpu=time.process_time()-cpu
    assert tuple(map(len,results))==COUNTS
    parity=[[{k:v for k,v in r.items() if k in ("label","fixture","mode","route","stage","full_digest","digest",
                     "queries","search","reads","execution_authorized","authorized")} for r in rows] for rows in results]
    digest=hashlib.sha256(json.dumps(parity,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return dict(cpu_seconds=cpu,wall_seconds=wall,receipt_digest=digest,counts=COUNTS)

def benchmark(parent,current,repetitions=5):
    for n,h in PARENT_BLOBS.items():
        if blob(parent/n)!=h:raise ValueError("Incorrect original parent blob "+n)
    # Exact common production source; only five files may differ.
    names={p.name for p in current.glob("*.py") if not p.name.startswith("test_")}
    for n in names-set(PARENT_BLOBS)-{Path(__file__).name}:
        if not (parent/n).is_file() or blob(parent/n)!=blob(current/n):
            raise ValueError("Unexpected differing common production source "+n)
    for n in MODULES:
        p=n+".py"
        if blob(parent/p)!=blob(current/p):raise ValueError("Mismatched fixture harness "+p)
    def run(path):
        return json.loads(subprocess.check_output([sys.executable,str(Path(__file__).resolve()),"--worker",str(path)],text=True))
    # Warm both variants once, then reverse their order on alternating pairs.
    warm=[run(parent),run(current)]
    samples={"parent":[],"current":[]}
    for i in range(repetitions):
        order=[("parent",parent),("current",current)]
        if i%2:order.reverse()
        for name,path in order:samples[name].append(run(path))
    hashes={r["receipt_digest"] for r in warm+[r for group in samples.values() for r in group]}
    if len(hashes)!=1:raise ValueError("Matched result/transport digest changed")
    md={name:{k:statistics.median(r[k] for r in arr) for k in ("cpu_seconds","wall_seconds")} for name,arr in samples.items()}
    return dict(parent=PARENT,original_blobs=PARENT_BLOBS,current_blobs={n:blob(current/n) for n in PARENT_BLOBS},
        fixture_count=sum(COUNTS),repetitions=repetitions,parity_digest=hashes.pop(),medians=md,samples=samples,
        limitation="Offline fixture replay, including fixture setup and call-count instrumentation; no network, model or market throughput measured.")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--parent",type=Path);p.add_argument("--current",type=Path,default=Path(__file__).resolve().parent);p.add_argument("--worker",type=Path);p.add_argument("--repetitions",type=int,default=5)
    a=p.parse_args()
    result=replay(a.worker.resolve()) if a.worker else benchmark(a.parent.resolve(),a.current.resolve(),a.repetitions)
    print(json.dumps(result,indent=2,sort_keys=True))
