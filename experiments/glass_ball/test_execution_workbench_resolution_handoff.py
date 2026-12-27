"""Exact protected-resolution scoped round fixture replay; no external authority."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import execution_workbench_gb1_resolution as resolution
import execution_workbench_round as rounds
import execution_workbench_retention as retention
import execution_workbench_sources as sources
import execution_workbench_queries as queries
from execution_workbench_archive import pack
from execution_intelligence import _fingerprint
from test_execution_workbench_pending_recovery import Clock
from test_execution_workbench_gb1_resolution import bundle,raw
from test_execution_workbench_sources import Reader,A,B
from test_execution_workbench_queries import Search
from test_execution_workbench_round import notes

OPTS=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1,anchors=[],
          query_policy="PRIORITY_TASK_COVERAGE",lead_policy="BOUNDED_PRIORITY_COVERAGE",max_fresh_reads=1)
IDS=["local:price","local:fee_rate","local:cost_per_sale"]

def start(case,waves,directives,reader,search,**extra):
    return resolution.start_resolution_checks(raw(case["protected_request"]),case["protected_request_sha256"],
          raw(case["resolution"]),case["resolution_sha256"],origin="FIXTURE",as_of="2026-12-25T23:00:00Z",
          focus={},check_ids=IDS,waves=waves,directives=directives,options=OPTS,
          search_reader=search,source_reader=reader,**extra)

def replay():
    rows=[]
    with patch.object(sources,"datetime",Clock),patch.object(queries,"datetime",Clock):
        cases=bundle()
        for name in ("complete_declarations_unresolved","shared_counter_and_support"):
            case=cases[name]
            for mode in ("clean","pending","failed","reviewed","archive"):
                if mode=="clean":waves=[]
                else:
                    first=start(case,[],[dict(check_id="local:fee_rate",urls=[A])],
                                Reader({A:None if mode=="failed" else "Fixture fee context"}),Search([]))
                    done=rounds.complete(first["round"],notes(first["round"]) if mode in ("reviewed","archive") else [],
                                         recheck_by="2027-01-01T00:00:00Z")
                    waves=pack(done["waves"]) if mode=="archive" else done["waves"]
                samples=[(name,case,[]),(name,case,[dict(check_id="local:cost_per_sale",urls=[B])])]
                if name=="complete_declarations_unresolved":
                    other="complete_declarations_claimed_pass"
                    samples.append((other,cases[other],[]))
                for variant,c,d in samples:
                    sr=Search([]);rd=Reader({B:"Fixture cost information"})
                    with patch.object(retention,"_check_wave",wraps=retention._check_wave) as v,patch.object(retention,"_project_history",wraps=retention._project_history) as p1,patch.object(rounds,"_project_history",wraps=rounds._project_history) as p2:
                        out=start(c,waves,d,rd,sr)
                    rows.append(dict(label=[name,mode,variant,"direct" if d else "none"],digest=_fingerprint(out),
                          reads=rd.reads,search=sr.calls,checks=v.call_count,prep_projections=p1.call_count,
                          dispatch_projections=p2.call_count,authorized=out["execution_authorized"]))
    return rows

class ResolutionHandoffTests(unittest.TestCase):
    def test_exact_full_receipts(self):
        old=json.loads(Path(__file__).with_name("goal5_resolution_handoff_baseline.json").read_text())
        updated=replay()
        self.assertEqual(len(old),25)
        self.assertEqual(len(updated),len(old))
        for before,after in zip(old,updated):
            with self.subTest(label=before["label"]):
                # Reviewed context can mutate the request; preserve its replay.
                # Regardless of changed task scope, the validated original wave is reusable.
                self.assertEqual(after,{**before,"checks":before["checks"]//2,
                    "dispatch_projections":before["dispatch_projections"] if (
                      before["label"][1] in ("reviewed","archive") and before["label"][0]==before["label"][2]) else 0})

    def test_public_injection_refused(self):
        case=bundle()["complete_declarations_unresolved"]
        rd=Reader({B:"Fixture"});sr=Search([])
        with self.assertRaises(TypeError):
            start(case,[],[],rd,sr,_handoff=([],{}))
        self.assertEqual(rd.reads,[]);self.assertEqual(sr.calls,[])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:print(json.dumps(replay(),indent=2,sort_keys=True))
    else:unittest.main()
