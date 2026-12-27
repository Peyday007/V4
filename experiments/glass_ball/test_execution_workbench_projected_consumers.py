"""Exact matched continuation and GB1 preparation fixtures, not live evidence."""
import gzip
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_continuation as cont
import execution_workbench_gb1 as gb1
import execution_workbench_sources as sources
from execution_workbench import build
from execution_workbench_round import start,complete
from test_execution_workbench_projected_workbench import measured
from test_execution_workbench_pending_recovery import Clock,SCOPES
from test_execution_workbench import request
from test_execution_workbench_round import notes
from test_execution_workbench_sources import Reader,A,B
from test_execution_workbench_gb1 import raw

C="https://fixture.example/continuation-c"
OPTS=dict(max_queries=0,max_urls_per_association=2,max_unique_urls=1,anchors=[],lead_policy="BOUNDED_PRIORITY_COVERAGE")

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock):
        for scope in SCOPES:
            q=request(*scope)
            task=next(t for t in build(q)["next_tasks"] if t["lever"]=="buyer")
            d=dict(task_id=task["task_id"],alternative=None,urls=[A,B])
            for mode in ("no_history","reviewed","failed","captured"):
                reader=Reader({A:None if mode=="failed" else "Exact fixture context"})
                first=start(q,[],[d],**OPTS,max_fresh_reads=0 if mode=="no_history" else 1,source_reader=reader)
                if mode=="no_history":
                    current,waves=q,[]
                else:
                    done=complete(first,notes(first) if mode=="reviewed" else [],recheck_by="2027-01-01T00:00:00Z")
                    current,waves=done["next_request"],done["waves"]
                other=start(current,waves,[dict(d,urls=[C])],**OPTS,max_fresh_reads=0)
                for method,origins,route in ((cont.plan_continuation,first,"single"),(cont.plan_multi_continuation,[first,other],"multi")):
                    rows.append(measured(cont,lambda:method(current,waves,origins,max_urls_per_association=2,
                        max_unique_urls=2,max_fresh_reads=2,retry_failed=True),[scope[0],mode,route],bool(waves)))
        fixture=json.loads(gzip.decompress(Path(__file__).with_name("goal5_g2_v17_v14_fixture_20261226.json.gz").read_bytes()))
        for case in fixture["cases"]:
            b,d=raw(case["request"])
            q=gb1.prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})["workbench_request"]
            selected=["local:price"]
            p=gb1.prepare_checks(b,d,q,[],selected)
            task=p["checks"]["local:price"]["task_id"]
            assert task
            for mode in ("no_history","reviewed","failed","captured","deselected"):
                if mode=="no_history":current,waves=q,[]
                else:
                    rr=start(p["request"],[],[dict(task_id=task,alternative=None,urls=[A])],**OPTS,
                             source_reader=Reader({A:None if mode=="failed" else "Synthetic exact scoped context"}))
                    done=complete(rr,notes(rr) if mode in ("reviewed","deselected") else [],recheck_by="2027-01-01T00:00:00Z")
                    current,waves=done["next_request"],done["waves"]
                ids=[] if mode=="deselected" else selected
                rows.append(measured(gb1,lambda:gb1.prepare_checks(b,d,current,waves,ids),
                    [case["label"],mode,"gb1"],bool(waves)))
    return rows

class ProjectedConsumersTests(unittest.TestCase):
    def test_exact_original_receipt_and_build_counts(self):
        old=json.loads(Path(__file__).with_name("goal5_projected_consumers_baseline.json").read_text())
        updated=replay()
        self.assertEqual(len(old),44)
        self.assertEqual(len(updated),len(old))
        for before,after in zip(old,updated):
            with self.subTest(label=before["label"]):
                self.assertEqual(after,{**before,"direct_builds":before["direct_builds"]-int(before["retained"])})
        self.assertTrue(any(not r["retained"] for r in updated))
        self.assertTrue(any(r["retained"] for r in updated))

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
