"""Synthetic search receipts only; no external calls or viable case claims."""
import copy
import unittest
from execution_intelligence import _fingerprint
from execution_workbench_round import start
from execution_workbench_query_progress import prepare_query_progress,start_query_progress,_spent_failed_searches,_exact_query_captures
from execution_workbench import build
from execution_workbench_continuation import _prior_leads
from test_execution_workbench import request

LIMITS=dict(max_queries=1,max_urls_per_association=1,max_unique_urls=1)
def hit(url,kind="web"):
    return dict(kind=kind,url=url,title="synthetic lead",snippet="")
class Reader:
    def __init__(self,hits):self.hits=hits;self.calls=[];self.reads=[]
    def search(self,q):self.calls.append(q["phrase"]);return copy.deepcopy(self.hits)
    def read(self,q,parser):self.reads.append(q);raise OSError("controlled failed fixture source")

def pair(req,reader):
    r1=start(req,[],[],anchors=[],search_reader=reader,source_reader=reader,**LIMITS)
    p1=prepare_query_progress(req,[],[r1],**LIMITS)
    r2=start_query_progress(req,[],[r1],expected_fingerprint=p1["progress_fingerprint"],
        search_reader=reader,source_reader=reader,**LIMITS)
    return r1,r2

class RejectedSearchProgressTests(unittest.TestCase):
    def test_two_rejected_only_receipts_hold_exact_phrase_and_move_other_unknown(self):
        cases=[
            ("fixture equipment access",[hit("http://127.0.0.1/private")]),
            ("fixture documentation",[hit("https://example.com/synthetic","unsupported")]),
            ("fixture scheduling service",[hit("file:///fixture"),hit("https://example.com/synthetic","unsupported")]),
            ("fixture license delivery",[hit("http://127.0.0.1/private"),hit("http://127.0.0.1/private"),None]),
        ]
        for name,hits in cases:
            with self.subTest(mechanism=name):
                req=request(name,"Eligible organizations","Synthetic scoped trial")
                reader=Reader(hits);r1,r2=pair(req,reader)
                self.assertEqual(reader.calls[0],reader.calls[1])
                self.assertEqual(reader.reads,[])
                p=prepare_query_progress(req,[],[r1,r2],**LIMITS)
                holds=p.get("temporary_failed_search_query_holds",[])
                self.assertEqual(len(holds),1)
                held=holds[0]
                self.assertEqual(len(held["attempts"]),2)
                self.assertTrue(all("REJECTED_LEADS" in x["outcomes"] for x in held["attempts"]))
                self.assertTrue(all(x["rejected_lead_count"]==sum(v is not None for v in hits) for x in held["attempts"]))
                self.assertEqual(p["next_action"],"IMPORT_EXACT_SEARCH_RESULT")
                self.assertNotEqual(p["round_preview"]["search_phrases"],[reader.calls[0]])
                unknown=next(t for t in p["round_preview"]["task_worksheet"] if t["task_id"]==held["task_id"])
                self.assertEqual(unknown["route"],"RETRIEVE_PRIMARY_CONTEXT")
                self.assertTrue(unknown["independent_review_required"])
                self.assertFalse(p["execution_authorized"])
                # Explicit retry still permitted; copying one receipt is not a second attempt.
                retry=prepare_query_progress(req,[],[r1,r2],retry_failed_searches=True,**LIMITS)
                self.assertEqual(retry["round_preview"]["search_phrases"],[reader.calls[0]])
                self.assertFalse(_spent_failed_searches(build(req),_exact_query_captures(build(req),{},[r1,r1]),set()))
                with self.assertRaisesRegex(ValueError,"unique original rounds"):
                    prepare_query_progress(req,[],[r1,r1],**LIMITS)
    def test_safe_mixed_and_forged_rejections_not_held(self):
        req=request("fixture mixed document","Eligible organizations","Synthetic scoped trial")
        reader=Reader([hit("http://127.0.0.1/private"),hit("https://example.com/synthetic")])
        r=start(req,[],[],anchors=[],search_reader=reader,source_reader=reader,**LIMITS)
        self.assertTrue(reader.reads)
        self.assertFalse(_spent_failed_searches(build(req),_exact_query_captures(build(req),{},[r,r]),set()))
        # Exact routing replay must not accept a caller-rehashed changed rejection list.
        bad=copy.deepcopy(r)
        bad["lead_routing"]["rejected_leads"].append(dict(query_id=bad["query_plan"]["queries"][0]["query_id"],lead=r["search_result"]["queries"][0]["hits"][1],reason="UNSUPPORTED_OR_UNSAFE_URL"))
        bad["round_fingerprint"]=_fingerprint({k:v for k,v in bad.items() if k!="round_fingerprint"})
        with self.assertRaisesRegex(ValueError,"rejected lead"):
            _prior_leads(bad)
if __name__=="__main__":unittest.main()
