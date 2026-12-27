"""Synthetic criterion routing must not hide exact disputed parent propositions."""
import copy
import unittest
from execution_workbench_sources import collect
from execution_workbench_decisions import challenge
from execution_workbench_scope_adjudication import prepare_scope_adjudication
from test_execution_workbench_sources import inputs,Reader
from test_execution_workbench import run

CRITERIA=[dict(key="scope",question="Exact synthetic criterion",matched_basis="Fixture basis",
               decision_consequence="Hold or independently review")]

def setup(name):
    req,_=inputs();req["scope"]=dict(req["scope"],business=name,plan_id=name)
    task=next(t for t in run(req)["tasks"] if t["lever"]=="permissions")
    tid=task["task_id"];a,b=task["alternatives"]
    def wave(alt,url,body,quote=None):
        d=[dict(task_id=tid,alternative=alt,urls=[url])]
        c=collect(req,d,reader=Reader({url:body}))
        note=dict(review_id=c["review_items"][0]["review_id"],quote=quote or body,
                  classification="SUPPORTS_CONTEXT",claim="Fixture assertion",decision_effect="Fixture scope")
        return dict(request=req,directives=d,collection=c,notes=[note],
            expected_fingerprint=c["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z")
    aw=wave(a,"https://one.example/mapped","Fixture mapped A")
    bw=wave(b,"https://two.example/mapped","Fixture mapped B")
    sw=wave(a,"https://one.example/dispute","Fixture disputed proposition. Adjacent detail.","Fixture disputed proposition.")
    ow=copy.deepcopy(sw);ow["notes"][0]["classification"]="OUT_OF_SCOPE"
    m=[dict(criterion="scope",alternative=z["directives"][0]["alternative"],
            review_ids=[z["notes"][0]["review_id"]],scope_match="MATCHED_CONTEXT") for z in (aw,bw)]
    return req,tid,a,b,aw,bw,sw,ow,m

def cell(result,alt):return next(c for c in result["cells"] if c["alternative"]==alt)

class DisputedParentMappingTests(unittest.TestCase):
    def test_unmapped_dispute_retains_both_verdicts_and_precise_adjudication(self):
        for name in ("fixture logistics coordination","fixture software access","fixture training delivery","fixture licensed asset"):
            with self.subTest(mechanism=name):
                req,tid,a,b,aw,bw,sw,ow,m=setup(name)
                waves=[aw,bw,sw,ow];rid=sw["notes"][0]["review_id"]
                r=challenge(req,waves,tid,CRITERIA,m)
                self.assertEqual(r["task_route"],"RESOLVE_CONFLICT")
                self.assertEqual(cell(r,a)["status"],"UNMAPPED_ACTIVE_PARENT_COUNTEREVIDENCE")
                self.assertEqual(cell(r,a)["unmapped_parent_counterevidence_ids"],[rid])
                self.assertEqual(cell(r,b)["status"],"CONTEXT_FOR_INDEPENDENT_REVIEW")
                self.assertEqual(len(r["active_scope_disputes"]),1)
                self.assertEqual({n["classification"] for n in r["active_counterevidence"]},{"SUPPORTS_CONTEXT","OUT_OF_SCOPE"})
                work=r["parent_counterevidence_scope_worklist"]
                self.assertEqual(len(work),1)
                self.assertEqual({r["active_counterevidence"][i]["classification"] for i in work[0]["counterevidence_indices"]},{"SUPPORTS_CONTEXT","OUT_OF_SCOPE"})
                q=prepare_scope_adjudication(req,waves,tid,CRITERIA,m,[])
                ca=cell(q,a);cb=cell(q,b)
                self.assertEqual(ca["route"],"EXACT_SCOPE_ASSESSMENT_REQUIRED")
                self.assertEqual(len(ca["scope_records"]),3)
                self.assertEqual(len(cb["scope_records"]),1)
                assessments=[dict(assessment_id=e["assessment_id"],scope_match="MATCHED_CONTEXT",reason="Fixture scope check")
                             for c in q["cells"] for e in c["scope_records"]]
                qr=prepare_scope_adjudication(req,waves,tid,CRITERIA,m,assessments)
                self.assertEqual(cell(qr,a)["route"],"MATCHED_CONTEXT_INCOMPLETE")
                self.assertEqual(cell(qr,b)["route"],"CONTEXT_FOR_INDEPENDENT_REVIEW")
                self.assertFalse(qr["execution_authorized"])
                # Explicit mapping does not silently treat disagreement as support.
                mapped=copy.deepcopy(m);mapped[0]["review_ids"].append(rid)
                rm=challenge(req,waves,tid,CRITERIA,mapped)
                self.assertEqual(cell(rm,a)["status"],"INCOMPLETE_CONTEXT")
                self.assertFalse(rm["best_proven"])

    def test_distinct_quote_expiry_and_other_alternative_controls(self):
        req,tid,a,b,aw,bw,sw,ow,m=setup("fixture controls")
        different=copy.deepcopy(ow);different["notes"][0]["quote"]="Adjacent detail."
        expired=copy.deepcopy(ow);expired["recheck_by"]="2026-12-26T00:00:00Z"
        for label,other,current in [("distinct quote",different,req),("expired verdict",expired,dict(req,as_of="2026-12-27T00:00:00Z"))]:
            with self.subTest(control=label):
                r=challenge(current,[aw,bw,sw,other],tid,CRITERIA,m)
                self.assertTrue(all(c["status"]=="CONTEXT_FOR_INDEPENDENT_REVIEW" for c in r["cells"]))
                self.assertFalse(r.get("active_scope_disputes"))
                self.assertFalse(r["active_counterevidence"])
if __name__=="__main__":unittest.main()
