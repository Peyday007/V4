"""Synthetic exact source classifications, never real commercial evidence."""
import copy
import unittest
from execution_workbench_sources import collect
from execution_workbench_retention import merge_context
from test_execution_workbench import request, run, finding

BODY="Fixture quoted requirement. Fixture irrelevant adjacent detail."
QUOTE="Fixture quoted requirement."
ALT_QUOTE="Fixture irrelevant adjacent detail."
URL="https://fixture.example.com/one"
class Reader:
    def read(self,*args):return BODY

def wave(req,classification="SUPPORTS_CONTEXT",quote=QUOTE,url=URL,cutoff="2027-01-01T00:00:00Z"):
    t=next(t for t in run(req)["next_tasks"] if t["lever"]=="buyer")
    ds=[dict(task_id=t["task_id"],alternative=None,urls=[url])]
    c=collect(req,ds,reader=Reader())
    notes=[dict(review_id=c["review_items"][0]["review_id"],quote=quote,
        classification=classification,claim="Fixture assertion",decision_effect="Fixture scope")]
    return dict(request=req,directives=ds,collection=c,notes=notes,
        expected_fingerprint=c["collection_fingerprint"],recheck_by=cutoff)

def task(result,lever):
    return next(t for t in result["workbench"]["tasks"] if t["lever"]==lever)

class ScopeDisputeTests(unittest.TestCase):
    def test_disputed_exact_proposition_blocks_readiness_and_reopens_dependencies(self):
        for case in ("fixture access service","fixture document subscription","fixture parts brokerage","fixture license fulfillment"):
            with self.subTest(case=case):
                req=request(case,"Fixture buyer","Fixture offer")
                s=wave(req); o=copy.deepcopy(s);o["notes"][0]["classification"]="OUT_OF_SCOPE"
                result=merge_context(req,[s,o])
                self.assertEqual(result["findings"][0]["status"],"CONFLICT")
                self.assertEqual(task(result,"buyer")["route"],"RESOLVE_CONFLICT")
                self.assertEqual(len(result["history"]),2)
                self.assertEqual([h["review"]["reviewed"][0]["classification"] for h in result["history"]],
                                 ["SUPPORTS_CONTEXT","OUT_OF_SCOPE"])
                row=next(r for r in result["unresolved"] if r["task_id"]==task(result,"buyer")["task_id"])
                dispute=row["scope_disputes"][0]
                self.assertEqual(dispute["quote"],QUOTE)
                self.assertEqual(dispute["url"],URL)
                self.assertEqual(dispute["claim"],"Fixture assertion")
                self.assertEqual(dispute["classifications"],["OUT_OF_SCOPE","SUPPORTS_CONTEXT"])
                self.assertFalse(result["execution_authorized"])
                self.assertFalse(result["best_proven"])
                # Previously ready context is not immune; offer must be blocked again.
                prior=merge_context(req,[s])["next_request"]
                prior={**prior,"findings":prior["findings"]+[finding(x) for x in run(req)["next_tasks"]
                        if x["lever"] in ("competitors","permissions")]}
                self.assertEqual(next(t for t in run(prior)["tasks"] if t["lever"]=="offer")["route"],
                                 "RETRIEVE_PRIMARY_CONTEXT")
                changed=merge_context(prior,[s,o])
                self.assertEqual(task(changed,"buyer")["route"],"RESOLVE_CONFLICT")
                self.assertEqual(task(changed,"offer")["route"],"DEFER_PREREQUISITES")
                # Opposite arrival ordering is still a dispute, not a support count.
                self.assertEqual(task(merge_context(req,[o,s]),"buyer")["route"],"RESOLVE_CONFLICT")

    def test_separate_quote_url_claim_effect_or_expiry_do_not_create_false_dispute(self):
        req=request();s=wave(req)
        different_claim=copy.deepcopy(s);different_claim["notes"][0].update(classification="OUT_OF_SCOPE",claim="Different proposition")
        different_effect=copy.deepcopy(s);different_effect["notes"][0].update(classification="OUT_OF_SCOPE",decision_effect="Different decision")
        for label,o in [
            ("separate quote",wave(req,"OUT_OF_SCOPE",quote=ALT_QUOTE)),
            ("separate URL",wave(req,"OUT_OF_SCOPE",url="https://fixture.example.com/two")),
            ("different claim",different_claim),("different effect",different_effect),
            ("expired dispute",wave(req,"OUT_OF_SCOPE",cutoff="2026-12-26T00:00:00Z"))
        ]:
            with self.subTest(control=label):
                now=dict(req,as_of="2026-12-27T00:00:00Z") if label=="expired dispute" else req
                result=merge_context(now,[s,o])
                self.assertEqual(result["findings"][0]["status"],"CONTEXT_READY")
                self.assertEqual(task(result,"buyer")["route"],"INDEPENDENT_SCOPE_AND_EVIDENCE_REVIEW")
                self.assertFalse(any(r.get("scope_disputes") for r in result["unresolved"]))
                self.assertFalse(result["execution_authorized"])
if __name__=="__main__":unittest.main()
