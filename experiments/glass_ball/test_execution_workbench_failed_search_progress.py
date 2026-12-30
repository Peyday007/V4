"""Synthetic failed/empty retry-budget fixtures, not commercial or live results."""
import unittest
from copy import deepcopy
from execution_workbench import build
from execution_workbench_query_progress import _spent_failed_searches,_exact_query_captures
from execution_intelligence import _fingerprint
from execution_workbench_round import start,complete
from execution_workbench_query_progress import prepare_query_progress,start_query_progress
from test_execution_workbench_empty_query_progress import CASES,BUDGET,Reader,first
from test_execution_workbench_query_progress import notes

def run_case(case,initial,retry):
    q,ids,opts,r,t=first(case,initial)
    p=prepare_query_progress(q,[],[r],**BUDGET)
    assert p["round_preview"]["search_phrases"]==t.searches
    assert not p.get("temporary_failed_search_query_holds")
    rr=Reader(retry)
    r2=start_query_progress(q,[],[r],expected_fingerprint=p["progress_fingerprint"],search_reader=rr,**BUDGET)
    assert rr.searches==t.searches and not rr.reads
    q3=dict(q,as_of="2027-01-04T11:00:00Z")
    m=prepare_query_progress(q3,[],[r,r2],**BUDGET)
    held=m["temporary_failed_search_query_holds"]
    assert [(x["task_id"],x["alternative"]) for x in held]==[(ids["first_gate"],None)]
    assert {a["search_fingerprint"] for a in held[0]["attempts"]}=={x["search_result"]["search_fingerprint"] for x in (r,r2)}
    assert len(held[0]["attempts"])==2
    assert m["next_action"]=="IMPORT_EXACT_SEARCH_RESULT" and m["next_round_options"] is None
    refopts=dict(opts,anchors=[a for a in opts["anchors"] if a["task_id"]==ids["second_gate"]],
        defer_associations=opts["defer_associations"]+[dict(task_id=ids["first_gate"],alternative=None)])
    manual=Reader("hit")
    ref=start(q3,[],[],**refopts,search_reader=manual,source_reader=manual)
    actual=Reader("hit")
    r3=start_query_progress(q3,[],[r,r2],expected_fingerprint=m["progress_fingerprint"],search_reader=actual,source_reader=actual,**BUDGET)
    assert r3["query_plan"]["queries"]==ref["query_plan"]["queries"] and r3["directives"]==ref["directives"]
    assert actual.searches==manual.searches and actual.reads==manual.reads
    assert r3["collection"]["review_items"][0]["task_id"]==ids["second_gate"]
    assert any(x["task_id"]==ids["first_gate"] and x["reason"]=="EXACT_NO_LEAD_SEARCH_RETRY_REQUIRED" for x in r3["unresolved"])
    out=complete(r3,notes(r3),recheck_by="2027-01-04T12:00:00Z")
    q4=dict(out["next_request"],as_of="2027-01-04T11:30:00Z")
    final=prepare_query_progress(q4,out["waves"],[r,r2,r3],**BUDGET)
    assert final["next_action"]=="RETRY_EXACT_FAILED_SEARCH_OR_NEW_QUERY"
    assert not final["round_preview"]["search_phrases"]
    gate=next(x for x in final["round_preview"]["task_worksheet"] if x["task_id"]==ids["first_gate"])
    assert gate["route"]=="RETRIEVE_PRIMARY_CONTEXT" and not gate["source_context_ids"]
    explicit=prepare_query_progress(q4,out["waves"],[r,r2,r3],retry_failed_searches=True,**BUDGET)
    assert explicit["round_preview"]["search_phrases"]==t.searches
    reader=Reader("hit")
    try:
        start_query_progress(q4,out["waves"],[r,r2,r3],expected_fingerprint=explicit["progress_fingerprint"],search_reader=reader,**BUDGET)
    except ValueError:pass
    else:raise AssertionError("unbound retry accepted")
    assert not reader.searches
    r4=start_query_progress(q4,out["waves"],[r,r2,r3],expected_fingerprint=explicit["progress_fingerprint"],retry_failed_searches=True,search_reader=reader,source_reader=reader,**BUDGET)
    assert reader.searches==t.searches and r4["collection"]["review_items"][0]["task_id"]==ids["first_gate"]
    assert not final["execution_authorized"] and not out["execution_authorized"]
    return dict(fixture=case[0],attempts=[initial,retry],parent_repeated=t.searches[0],new_query=actual.searches[0],
                search_calls=len(actual.searches),source_reads=len(actual.reads),reviews=len(r3["collection"]["review_items"]),manual_parity=True,unknown_retained=True)

class FailedSearchProgressTests(unittest.TestCase):
    def test_four_distinct_mechanisms(self):
        for case,mode in zip(CASES,("error","invalid","overflow","error")):
            with self.subTest(case=case[0]):self.assertTrue(run_case(case,mode,mode)["manual_parity"])
    def test_mixed_empty_failure_does_not_starve(self):
        self.assertTrue(run_case(CASES[0],"error","empty")["manual_parity"])
    def test_changed_exact_literal_not_held(self):
        q,ids,opts,r,t=first(CASES[0],"error")
        r2=start(q,[],[],**opts,search_reader=Reader("error"))
        newopts=dict(opts,anchors=[dict(a,intent="Resolve original scope") if a["task_id"]==ids["first_gate"] else a for a in opts["anchors"]])
        r3=start(dict(q,as_of="2027-01-04T11:00:00Z"),[],[],**newopts,search_reader=Reader("error"))
        m=prepare_query_progress(dict(q,as_of="2027-01-04T11:30:00Z"),[],[r,r2,r3],**BUDGET)
        self.assertFalse(m.get("temporary_failed_search_query_holds"))
        self.assertEqual(m["round_preview"]["search_phrases"],[r3["query_plan"]["queries"][0]["phrase"]])
    def test_invalid_retry_flag_rejected(self):
        q,ids,opts,r,t=first(CASES[0],"error")
        with self.assertRaises(ValueError):prepare_query_progress(q,[],[r],retry_failed_searches="yes",**BUDGET)
    def test_exact_receipt_copy_does_not_consume_second_attempt(self):
        q,ids,opts,r,t=first(CASES[0],"error")
        shadow=dict(r,round_fingerprint="1"*64)
        anchors={(a["task_id"],a["alternative"]):a for a in opts["anchors"]}
        work=build(q)
        self.assertEqual(_spent_failed_searches(work,_exact_query_captures(work,anchors,[r,shadow]),set()),[])
        # A forged outer fingerprint cannot enter the public replay path.
        with self.assertRaises(ValueError):prepare_query_progress(q,[],[r,shadow],**BUDGET)
    def test_matching_hit_prevents_failed_only_hold(self):
        q,ids,opts,r,t=first(CASES[0],"error")
        r2=start(q,[],[],**opts,search_reader=Reader("invalid"))
        hit=Reader("hit")
        r3=start(dict(q,as_of="2027-01-04T11:00:00Z"),[],[],**opts,search_reader=hit,source_reader=hit)
        anchors={(a["task_id"],a["alternative"]):a for a in opts["anchors"]}
        work=build(q)
        self.assertEqual(_spent_failed_searches(work,_exact_query_captures(work,anchors,[r,r2,r3]),set()),[])
    def test_malformed_counter_prevents_hold(self):
        q,ids,opts,r,t=first(CASES[0],"error")
        r2=start(q,[],[],**opts,search_reader=Reader("error"))
        bad=deepcopy(r2);bad["search_result"]["queries"][0]["invalid_row_count"]=True
        # The public path now validates receipt accounting before indexing;
        # rehash both envelopes so the malformed counter is the actual veto.
        sr=bad["search_result"]
        sr["search_fingerprint"]=_fingerprint({k:v for k,v in sr.items() if k!="search_fingerprint"})
        bad["round_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="round_fingerprint"})
        with self.assertRaisesRegex(ValueError,"inconsistent bounded search receipt accounting"):
            prepare_query_progress(q,[],[r,bad],**BUDGET)
    def test_unanchored_repeated_failure(self):
        q,ids,opts,r,t=first(CASES[0],"error",anchored=False)
        r2=start(q,[],[],**opts,search_reader=Reader("error"))
        m=prepare_query_progress(dict(q,as_of="2027-01-04T11:00:00Z"),[],[r,r2],**BUDGET)
        self.assertEqual(m["temporary_failed_search_query_holds"][0]["task_id"],ids["first_gate"])
        self.assertNotEqual(m["round_preview"]["search_phrases"],t.searches)
