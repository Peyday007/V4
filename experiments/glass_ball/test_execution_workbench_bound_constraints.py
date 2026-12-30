"""Synthetic exact reviewed bound lines; never real terms or recommendations."""
import unittest
from copy import deepcopy
from test_execution_workbench_sources import inputs,Reader,A,B
from execution_workbench_sources import collect
from test_execution_workbench_numeric import BASIS
from execution_workbench_priority_value import prioritize

BASIS_TIME={"unit":"minutes","currency":None,"denominator":"per eligible unit","period":"per month"}
BASIS_DAYS={"unit":"days","currency":None,"denominator":"per service unit","period":"per contract"}


def terms(basis):
    return " ".join((basis["currency"] if basis["unit"]=="currency" else basis["unit"],basis["denominator"],basis["period"]))


def case(a,b,basis=BASIS,operator="AT_MOST",threshold="10",*,raw_bodies=None,classification="SUPPORTS_CONTEXT"):
    req,ds=inputs();ds=ds[:2]
    body=raw_bodies or {A:a,B:b}
    col=collect(req,ds,reader=Reader(body))
    notes=[dict(review_id=x["review_id"],quote=a if x["url"]==A else b,
                classification=classification if x["url"]==A else "SUPPORTS_CONTEXT",
                claim="Synthetic exact bound fixture",decision_effect="Independently verify matched stated term")
           for x in col["review_items"]]
    waves=[dict(request=req,directives=ds,collection=col,notes=notes,
                expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z")]
    criteria=[dict(key="term",question="Compare fixture stated terms",matched_basis="Exact supplied unit and term",
                   decision_consequence="Check declared necessary limit")]
    mappings=[dict(criterion="term",alternative=x["alternative"],review_ids=[x["review_id"]],scope_match="MATCHED_CONTEXT") for x in col["review_items"]]
    measures=[dict(criterion="term",basis=basis,baseline="Owned")]
    policy=dict(objective=req["scope"]["objective"],constraints=[dict(criterion="term",basis=basis,operator=operator,threshold=threshold)])
    return [req,waves,ds[0]["task_id"],criteria,mappings,measures,[],policy]


def by_alt(report):
    return {x["alternative"]:x for x in report["bound_cells"]}


class BoundConstraintTests(unittest.TestCase):
    def test_concrete_new_decision_coverage_and_no_scalar_promotion(self):
        from execution_workbench_bound_constraints import diagnose
        for basis in (BASIS,BASIS_TIME,BASIS_DAYS):
            suffix=terms(basis)
            for op,left,right,left_expected,right_expected in (
                ("AT_MOST","at most 10","at least 11","CONDITIONAL_BOUND_SATISFACTION","CONDITIONAL_BOUND_BREACH"),
                ("AT_LEAST","at least 10","at most 9","CONDITIONAL_BOUND_SATISFACTION","CONDITIONAL_BOUND_BREACH"),
                ("AT_MOST","at least 10","at most 12","UNKNOWN","UNKNOWN"),
                ("AT_LEAST","at most 10","at least 8","UNKNOWN","UNKNOWN")):
                args=case(left+" "+suffix,right+" "+suffix,basis,op)
                old=prioritize(*args);out=diagnose(*args)
                rows=by_alt(out)
                self.assertEqual(out["scalar_priority"],old)
                self.assertEqual(rows["Owned"]["constraint_tests"][0]["status"],left_expected)
                self.assertEqual(rows["Authorized brokerage"]["constraint_tests"][0]["status"],right_expected)
                self.assertTrue(all(x["local_quote_value_for_triage"] is None for x in old["numeric_comparison"]["comparisons"][0]["cells"]))
                self.assertFalse(out["execution_authorized"])
                self.assertFalse(out["best_proven"])
                self.assertIsNone(out["selected_alternative"])

    def test_clipped_negation_compound_and_estimate_held(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS)
        a="at most 5 "+suffix;b="at least 11 "+suffix
        for fragment,body in ((a,"not "+a),(a,"if approved, "+a),(a,a+" or more"),
            (a,a+"\nnot "+a),(a,"not\n"+a+" or less"),
            (a,"not\n"+a),(a,"not\r\n"+a),(a,"estimated\n"+a),
            (a,"not\n\n"+a),(a,"subject to\n"+a),
            (a,"if approved:\n"+a),(a,"unless waived,\r\n"+a),
            (a,"if approved, subject to final review:\n"+a),(a,"if approved, otherwise restricted:\n"+a),
            (a,"General terms, if approved:\n"+a),(a,"10–\n"+a),(a,a+"\n/year"),
            (a,a+"\n or more"),(a,a+"\r\n or less"),(a,a+"\n unless approved"),
            ("approximately 5 "+suffix,"approximately 5 "+suffix),
            ("at most 5 "+suffix+" or 6 "+suffix,"at most 5 "+suffix+" or 6 "+suffix),
            ("up to 5 "+suffix,"up to 5 "+suffix),
            ("at most 5 EUR per eligible unit per month","at most 5 EUR per eligible unit per month")):
            with self.subTest(body=body):
                out=diagnose(*case(fragment,b,raw_bodies={A:body,B:b}))
                row=by_alt(out)["Owned"]
                self.assertEqual(row["constraint_tests"][0]["status"],"UNKNOWN")
                self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])

    def test_stale_scope_and_counterevidence_held_current_unchanged(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS)
        for mode in ("stale","scope","contrary"):
            args=case("at most 5 "+suffix,"at least 11 "+suffix,classification="CONTRADICTS" if mode=="contrary" else "SUPPORTS_CONTEXT")
            if mode=="stale":args[0]=dict(args[0],as_of="2027-02-01T00:00:00Z")
            if mode=="scope":args[4][0]["scope_match"]="MISMATCH"
            out=diagnose(*args);self.assertEqual(by_alt(out)["Owned"]["constraint_tests"][0]["status"],"UNKNOWN")
            self.assertFalse(out["execution_authorized"])

    def test_unmapped_competing_parent_and_contradictory_interval_never_clear(self):
        from execution_workbench_bound_constraints import diagnose
        suffix=terms(BASIS);newurl="https://third.example/terms"
        args=case("at most 5 "+suffix,"at least 11 "+suffix)
        req,waves,tid=args[:3]
        directives=[dict(task_id=tid,alternative="Owned",urls=[newurl])]
        quote="at least 7 "+suffix
        col=collect(req,directives,reader=Reader({newurl:quote}))
        rid=col["review_items"][0]["review_id"]
        waves.append(dict(request=req,directives=directives,collection=col,
            notes=[dict(review_id=rid,quote=quote,classification="SUPPORTS_CONTEXT",
                        claim="Separate synthetic bound",decision_effect="Review exact matched basis")],
            expected_fingerprint=col["collection_fingerprint"],recheck_by="2027-01-01T00:00:00Z"))
        row=by_alt(diagnose(*args))["Owned"]
        self.assertFalse(row["quoted_bounds_admitted_for_conditional_triage"])
        self.assertIn("UNMAPPED_COMPETING_PARENT_BOUND_CONTEXT",row["holds"])
        c=row["competing_parent_candidates"][0]
        disposition=dict(candidate_id=c["candidate_id"],disposition="NOT_RELEVANT",reason="Synthetic explicit scope disposition")
        cleared=by_alt(diagnose(*args,parent_candidate_reviews=[disposition]))["Owned"]
        self.assertEqual(cleared["constraint_tests"][0]["status"],"CONDITIONAL_BOUND_SATISFACTION")
        args[4][0]["review_ids"].append(rid)
        mapped=by_alt(diagnose(*args))["Owned"]
        self.assertIn("CONFLICTING_QUOTED_BOUNDS",mapped["holds"])
        self.assertEqual(mapped["constraint_tests"][0]["status"],"UNKNOWN")
        self.assertEqual(len(mapped["quoted_bounds"]),2)

    def test_cli(self):
        from execution_workbench_bound_constraints import diagnose
        from execution_workbench_cli import dispatch
        args=case("no more than 8 "+terms(BASIS),"no less than 11 "+terms(BASIS))
        fields=("request","waves","task_id","criteria","mappings","measures","observations","policy")
        self.assertEqual(diagnose(*args),dispatch(dict(operation="diagnose_quoted_bound_constraints",**dict(zip(fields,args)))))


if __name__=="__main__":unittest.main()
