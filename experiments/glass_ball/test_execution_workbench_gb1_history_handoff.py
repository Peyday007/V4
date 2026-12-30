"""Controlled exact GB1 scoped dispatch history and transport replay."""
import hashlib
import lzma
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_gb1 as gb1
import execution_workbench_round as rounds
import execution_workbench_retention as retention
import execution_workbench_sources as sources
import execution_workbench_queries as queries
from execution_workbench_archive import pack
from execution_intelligence import _fingerprint
from test_execution_workbench_pending_recovery import Clock
from test_execution_workbench_gb1 import raw
from test_execution_workbench_gb1_v17 import FIXTURE,SHA
from test_execution_workbench_sources import Reader,A,B
from test_execution_workbench_queries import Search
from test_execution_workbench_round import notes

OPTS=dict(max_queries=2,max_urls_per_association=1,max_unique_urls=1,anchors=[],
          query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)

def load_fixture():
    original=FIXTURE.read_bytes()
    if hashlib.sha256(original).hexdigest()!=SHA:
        raise ValueError("pinned historical G2 fixture digest mismatch")
    return json.loads(lzma.decompress(original))


def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
        fixture=load_fixture()
        for case in fixture["cases"]:
            if case["label"] not in ("scalar","translated","stage-fit","stage-translation"):continue
            b,d=raw(case["wrapper"]["current_request"])
            q=gb1.prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})["workbench_request"]
            selected=["local:price","local:cost_per_sale"]
            p=gb1.prepare_checks(b,d,q,[],selected)
            task=p["checks"]["local:price"]["task_id"]
            for mode in ("clean","pending","failed","reviewed","changed","archive"):
                if mode=="clean":current,waves=q,[]
                else:
                    first=rounds.start(p["request"],[],[dict(task_id=task,alternative=None,urls=[A])],
                                 **OPTS,source_reader=Reader({A:None if mode=="failed" else "Fixture exact price scope"}))
                    done=rounds.complete(first,notes(first) if mode in ("reviewed","changed","archive") else [],
                                         recheck_by="2027-01-01T00:00:00Z")
                    current,waves=(p["request"] if mode=="changed" else done["next_request"]),done["waves"]
                    if mode=="archive":waves=pack(waves)
                for route in ("direct","anchor","none"):
                    direct=[dict(check_id="local:cost_per_sale",urls=[B])] if route=="direct" else []
                    anchors=[dict(check_id="local:cost_per_sale",scope_anchor=current["scope"]["business"],intent="Verify cost per sale")] if route=="anchor" else []
                    sr=Search([dict(kind="web",url=B)]);rd=Reader({B:"Controlled cost context"})
                    with patch.object(retention,"_check_wave",wraps=retention._check_wave) as v,patch.object(retention,"_project_history",wraps=retention._project_history) as p1,patch.object(rounds,"_project_history",wraps=rounds._project_history) as p2:
                        out=gb1.start_gb1_checks(b,d,current,waves,selected,directives=direct,
                          options=dict(OPTS,anchors=anchors,association_key="GB1_CHECK_ID"),search_reader=sr,source_reader=rd)
                    rows.append(dict(label=[case["label"],mode,route],digest=_fingerprint(out),
                          search=sr.calls,reads=rd.reads,checks=v.call_count,prep_projections=p1.call_count,
                          dispatch_projections=p2.call_count,authorized=out["execution_authorized"]))
    return rows

class HistoryHandoffTests(unittest.TestCase):
    def test_no_public_projection_injection(self):
        fixture=load_fixture()
        b,d=raw(fixture["cases"][0]["wrapper"]["current_request"])
        q=gb1.prepare(b,d,origin="FIXTURE",as_of="2026-12-25T13:00:00Z",focus={})["workbench_request"]
        rd=Reader({B:"Fixture"});sr=Search([])
        with self.assertRaises(TypeError):
            gb1.start_gb1_checks(b,d,q,[],["local:price"],directives=[],options=OPTS,
                                 search_reader=sr,source_reader=rd,_handoff=([],{}))
        with self.assertRaises(TypeError):
            gb1.prepare_checks(b,d,q,[],["local:price"],_handoff=([],{}))
        with self.assertRaises(ValueError):
            gb1.start_gb1_checks(b,d,q,[],["local:price"],directives=[],options=dict(OPTS,_handoff=([],{})),
                                 search_reader=sr,source_reader=rd)
        self.assertEqual(rd.reads,[])
        self.assertEqual(sr.calls,[])

    def test_exact_retained_dispatch_parity(self):
        old=json.loads(Path(__file__).with_name("goal5_gb1_history_handoff_baseline.json").read_text())
        updated=replay()
        self.assertEqual(len(old),72)
        self.assertEqual(len(updated),len(old))
        for before, after in zip(old,updated):
            with self.subTest(label=before["label"]):
                mode=before["label"][1]
                expected={**before,"checks":before["checks"]//2,
                          "dispatch_projections":before["dispatch_projections"] if mode=="changed" else 0}
                self.assertEqual(after,expected)

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
