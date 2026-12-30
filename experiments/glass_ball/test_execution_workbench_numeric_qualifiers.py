"""Bound/estimate cues cannot become exact scalar evidence. Synthetic only."""
import unittest

from execution_workbench_numeric import compare,extract_numeric_observations
from execution_workbench_priority_round import prepare_literal_priority
from test_execution_workbench_numeric import case
from test_execution_workbench_numeric_body_boundary import TERM
from test_execution_workbench_numeric_fragments import replace_owned
from test_execution_workbench_priority_value import fixture,rows
from execution_workbench_sources import collect
from test_execution_workbench_sources import Reader


class NumericQualifiers(unittest.TestCase):
    def held(self,body,*,crop=False):
        args=case(a=body)
        if crop:args[1][0]["notes"][0]["quote"]=TERM
        with self.assertRaises(ValueError):compare(*args)
        out=extract_numeric_observations(*args[:-1])
        self.assertEqual(out["cells"][0]["status"],"AMBIGUOUS_LITERAL_CONTEXT")
        self.assertEqual(out["cells"][0]["literal_candidates"],[])
        self.assertEqual(out["comparison"]["comparisons"][0]["differences"],[])
        return out["cells"][0]["ambiguous_literal_fragments"]

    def test_direct_ceiling_floor_estimate_cues_held(self):
        for prefix in ("up to","at most","at least","starting at","starts from","as low as",
                       "no more than","not to exceed","less than","more than","less than or equal to","greater than or equal to","under","over",
                       "maximum of","minimum","max.","approx.","approximately","est.","estimated at:","estimated cost:",
                       "projection; expected","typical","average","from","Fee (estimated):"):
            with self.subTest(prefix=prefix):
                parts=self.held(prefix+" "+TERM)
                self.assertEqual(parts[0]["reason"],"AMBIGUOUS_QUALIFIED_NUMERIC_CONTEXT")

    def test_postfix_qualifiers_held(self):
        for suffix in (" minimum"," maximum"," (estimated)"," [approx.]"," estimate",", estimated",", minimum"," at least"," or more"," and up"):
            with self.subTest(suffix=suffix):self.held(TERM+suffix)

    def test_cropped_bound_and_estimate_cues_held_on_original_body(self):
        for body in ("up to "+TERM,"estimated at: "+TERM,TERM+" (estimated)",TERM+" maximum"):
            with self.subTest(body=body):
                self.assertEqual(self.held(body,crop=True)[0]["reason"],"AMBIGUOUS_ORIGINAL_BODY_BOUNDARY")

    def test_exact_labels_and_separate_prose_do_not_trigger_qualifiers(self):
        for body in ("Fee: "+TERM,"Actual quoted charge = "+TERM,
                     "Minimum order is separate. Fee: "+TERM,
                     "A different area has estimated pricing. Charge: "+TERM,
                     TERM+"; estimates for other scopes are separate"):
            with self.subTest(body=body):
                self.assertEqual(compare(*case(a=body))["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

    def test_direct_negated_and_wrapped_qualifiers_use_original_body(self):
        for body in ("not "+TERM,"no "+TERM,"not\n"+TERM,"never\r\n"+TERM,
                     "estimated\r\n"+TERM,"indicative price\n\n"+TERM,"at most\n\n"+TERM,
                     "estimated\n\n"+TERM,"if approved:\n"+TERM,
                     "unless waived,\r\n"+TERM,"if approved: "+TERM,
                     "if approved, otherwise restricted:\n"+TERM,
                     "General terms, if approved:\n"+TERM,"10–\n"+TERM,"10 /\r\n"+TERM,"-\n"+TERM,
                     TERM+"\n or more",TERM+"\r\n (estimated)",
                     TERM+"\n unless approved",TERM+" unless approved",TERM+" if approved",
                     TERM+" subject to approval",TERM+"\n and another 20 USD",TERM+"\n/year",TERM+"\n– 15 units"):
            for crop in (False,True):
                with self.subTest(body=body,crop=crop):self.held(body,crop=crop)

    def test_unrelated_adjacent_heading_retains_exact_term(self):
        for body in ("Fee:\n"+TERM,"Terms\r\n"+TERM+"\r\nEnd of fixture",
                     "Estimated pricing for another area.\n"+TERM,
                     TERM+"\nIndependent notes",TERM+"\nOther terms: applicable separately",
                     "No fee in another region. Actual charge: "+TERM,
                     "---\n"+TERM,TERM+"\n- Separate note"):
            for crop in (False,True):
                with self.subTest(body=body,crop=crop):
                    args=case(a=body)
                    if crop:args[1][0]["notes"][0]["quote"]=TERM
                    self.assertEqual(compare(*args)["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

    def test_long_unrelated_preceding_line_is_not_a_qualifier(self):
        from execution_workbench_numeric import _boundary_reason
        prefix="Unrelated "+" "*100000+"Heading\n"
        self.assertIsNone(_boundary_reason(prefix+TERM,len(prefix),len(prefix+TERM),currency=True))

    def test_wrapped_quote_cannot_create_conditional_deferral(self):
        for body in ("not "+TERM,"estimated\r\n"+TERM,
                     "if approved:\n"+TERM,TERM+"\n or more"):
            with self.subTest(body=body):
                args,policy=fixture();replace_owned(args,body)
                p=prepare_literal_priority(*args[:-1],policy)["preparation"]
                r=rows(p["priority"])
                self.assertEqual(r["charge","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
                self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
                self.assertFalse(r["time","Owned"]["conditionally_nondecisive"])

    def test_qualified_quote_cannot_defer_missing_conjunctive_constraint(self):
        args,policy=fixture();replace_owned(args,"up to "+TERM)
        p=prepare_literal_priority(*args[:-1],policy)["preparation"]
        r=rows(p["priority"])
        self.assertEqual(r["charge","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
        self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertFalse(r["time","Owned"]["conditionally_nondecisive"])

    def test_unmapped_qualified_parent_same_value_remains_explicit_scope_candidate(self):
        args=list(case())
        other=dict(args[1][0]["directives"][0],urls=["https://third.example/terms"])
        body="Starting at "+TERM
        c=collect(args[0],[other],reader=Reader({other["urls"][0]:body}))
        item=c["review_items"][0]
        note=dict(review_id=item["review_id"],quote=body,classification="SUPPORTS_CONTEXT",
                  claim="Synthetic quoted term",decision_effect="Independent scope review")
        args[1].append(dict(request=args[0],directives=[other],collection=c,notes=[note],
            expected_fingerprint=c["collection_fingerprint"],recheck_by=args[1][0]["recheck_by"]))
        row=compare(*args)["comparisons"][0]["cells"][0]
        self.assertIsNone(row["local_quote_value_for_triage"])
        self.assertIn("UNMAPPED_COMPETING_NUMERIC_CONTEXT",row["local_reasons"])
        self.assertTrue(row["competing_parent_candidates"][0]["ambiguous_literal_fragments"])


if __name__=="__main__":unittest.main()
