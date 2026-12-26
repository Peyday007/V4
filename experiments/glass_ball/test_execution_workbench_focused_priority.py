"""Explicit criterion-focused dispatch; controlled synthetic reads only."""
import unittest
import json
from execution_workbench_priority_round import start_priority,prepare_priority
from execution_workbench_priority_benchmark import CASE_SPECS,_fixture,Search,Reader

OPTIONS=dict(max_queries=36,max_urls_per_association=1,max_unique_urls=36,anchors=[])

def replay():
    rows=[]
    for spec in CASE_SPECS:
        args,_,urls,phrases,bodies,_=_fixture(spec)
        arms=[]
        for scope in ("GENERAL_WORKBENCH","EXACT_PRIORITY_CRITERIA"):
            search=Search(urls);reader=Reader(bodies)
            opts=dict(OPTIONS,dispatch_scope=scope) if scope=="EXACT_PRIORITY_CRITERIA" else OPTIONS
            result=start_priority(*args,directives=[],options=opts,search_reader=search,source_reader=reader)
            chosen=[p for p in search.calls if p in phrases]
            other=[p for p in search.calls if p not in phrases]
            arms.append((result,chosen,other,reader.calls))
        a,b=arms
        assert a[1]==b[1] and a[3]==b[3] and not b[2]
        assert a[0]["priority"]==b[0]["priority"] and a[0]["workbench"]==b[0]["workbench"]
        assert not b[0]["execution_authorized"]
        rows.append(dict(fixture=spec[0],wanted_queries=len(a[1]),extra_before=len(a[2]),extra_after=len(b[2]),
             same_reader_vector=True,exact_priority_and_workbench=True,execution_authorized=False))
    return rows

class FocusedPriorityTests(unittest.TestCase):
    def test_focused_queries_preserve_exact_wanted_work_and_other_unknowns(self):
        rows=replay()
        self.assertGreater(sum(r["extra_before"] for r in rows),0)
        self.assertEqual(sum(r["extra_after"] for r in rows),0)

    def test_reject_unrelated_explicit_lead_or_anchor_before_transport(self):
        args,_,_,_,_,_=_fixture(CASE_SPECS[0])
        pre=prepare_priority(*args)
        other=next(t["task_id"] for t in pre["workbench"]["next_tasks"] if t["lever"]=="buyer")
        search=Search({});reader=Reader({})
        opts=dict(OPTIONS,dispatch_scope="EXACT_PRIORITY_CRITERIA")
        with self.assertRaises(ValueError):
            start_priority(*args,directives=[dict(task_id=other,alternative=None,urls=["https://one.example/terms"])],options=opts,search_reader=search,source_reader=reader)
        with self.assertRaises(ValueError):
            start_priority(*args,directives=[],options=dict(opts,anchors=[dict(task_id=other,alternative=None,scope_anchor="Fixture",alternative_anchor=None,intent="Check")]),search_reader=search,source_reader=reader)
        self.assertEqual(search.calls,[]);self.assertEqual(reader.calls,[])

if __name__=="__main__":
    import sys
    if sys.argv[1:]==["--receipt"]:
        rows=replay()
        print(json.dumps(dict(protocol="goal5_focused_priority_query_replay_v1",cases=rows,
            wanted_queries_each=sum(r["wanted_queries"] for r in rows),
            extra_before=sum(r["extra_before"] for r in rows),extra_after=sum(r["extra_after"] for r in rows),
            exact_scope_priority_parity=len(rows),actual_market_superiority_proven=False,execution_authorized=False),sort_keys=True,indent=2))
    else:unittest.main()
