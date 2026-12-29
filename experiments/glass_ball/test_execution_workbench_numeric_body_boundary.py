"""Original-body lexical binding; synthetic receipts only."""
import unittest
from test_execution_workbench_numeric import case, BASIS
from test_execution_workbench_priority_value import fixture, rows
from test_execution_workbench_numeric_fragments import replace_owned
from execution_workbench_numeric import compare, extract_numeric_observations
from execution_workbench_priority_round import prepare_literal_priority, prepare_priority
from execution_workbench_tools import prepare_tool_choice, start_tool_choice, map_tool_choice_context, compare_tool_terms
from execution_workbench_round import complete
from test_execution_workbench_tools import inputs
from test_execution_workbench_round import notes
from test_execution_workbench_sources import Reader, A
from execution_workbench_sources import collect

TERM="12.50 USD per eligible unit per month"


class OriginalBodyBoundary(unittest.TestCase):
    def test_cropped_exact_quote_cannot_hide_lexical_context(self):
        for body in ("10–"+TERM,"1"+TERM,"− "+TERM,TERM+"/year",TERM+" or year"):
            with self.subTest(body=body):
                args=case(a=body)
                args[1][0]["notes"][0]["quote"]=TERM
                with self.assertRaises(ValueError):compare(*args)
                out=extract_numeric_observations(*args[:-1])
                row=out["cells"][0]
                self.assertEqual(row["literal_candidates"],[])
                self.assertEqual(row["ambiguous_literal_fragments"][0]["reason"],"AMBIGUOUS_ORIGINAL_BODY_BOUNDARY")
                self.assertEqual(out["comparison"]["comparisons"][0]["differences"],[])

    def test_clean_cropped_quote_retains_scalar_and_unrelated_body_terms_do_not_expand_scope(self):
        args=case(a="Fee: "+TERM+"; unrelated line 20.00 USD per eligible unit per month")
        args[1][0]["notes"][0]["quote"]=TERM
        out=compare(*args)["comparisons"][0]
        self.assertEqual(out["status"],"CONDITIONAL_ARITHMETIC")

    def test_multiple_occurrences_require_unambiguous_literal_binding(self):
        args=case(a=TERM+"; range 10–"+TERM)
        args[1][0]["notes"][0]["quote"]=TERM
        self.assertEqual(extract_numeric_observations(*args[:-1])["cells"][0]["status"],"AMBIGUOUS_LITERAL_CONTEXT")
        args=case(a=TERM+"; again "+TERM)
        args[1][0]["notes"][0]["quote"]=TERM
        self.assertEqual(compare(*args)["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

    def test_large_ambiguous_occurrence_set_held_not_silent_prefix(self):
        args=case(a="; ".join([TERM]*129))
        args[1][0]["notes"][0]["quote"]=TERM
        row=extract_numeric_observations(*args[:-1])["cells"][0]
        self.assertEqual(row["status"],"AMBIGUOUS_LITERAL_CONTEXT")
        self.assertEqual(row["ambiguous_literal_fragments"][0]["reason"],"ORIGINAL_QUOTE_OCCURRENCE_CAPACITY")

    def test_priority_round_cropped_range_does_not_defer_decisive_check(self):
        args,policy=fixture()
        c=replace_owned(args,"10–"+TERM)
        rid=next(r["review_id"] for r in c["review_items"] if r["alternative"]=="Owned")
        next(n for n in args[1][0]["notes"] if n["review_id"]==rid)["quote"]=TERM
        with self.assertRaises(ValueError):prepare_priority(*args,policy)
        p=prepare_literal_priority(*args[:-1],policy)["preparation"]
        r=rows(p["priority"])
        self.assertEqual(r["charge","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
        self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")

    def test_cropped_parent_candidate_remains_unmapped_ambiguity(self):
        args=list(case())
        other=dict(args[1][0]["directives"][0],urls=["https://third.example/terms"])
        c=collect(args[0],[other],reader=Reader({other["urls"][0]:"10–"+TERM}))
        item=c["review_items"][0]
        note=dict(review_id=item["review_id"],quote=TERM,classification="SUPPORTS_CONTEXT",
                  claim="Fixture competing term",decision_effect="Independent scope assessment")
        args[1].append(dict(request=args[0],directives=[other],collection=c,notes=[note],
            expected_fingerprint=c["collection_fingerprint"],recheck_by=args[1][0]["recheck_by"]))
        row=compare(*args)["comparisons"][0]["cells"][0]
        self.assertIsNone(row["local_quote_value_for_triage"])
        self.assertIn("UNMAPPED_COMPETING_NUMERIC_CONTEXT",row["local_reasons"])
        self.assertEqual(row["competing_parent_candidates"][0]["ambiguous_literal_fragments"][0]["reason"],
                         "AMBIGUOUS_ORIGINAL_BODY_BOUNDARY")

    def test_provider_terms_direct_and_round_share_original_body_binding(self):
        req,p,impls=inputs();prep=prepare_tool_choice(req,[],p,impls,[])
        tid=prep["criterion_links"]["quoted_pricing"]
        opts=dict(max_queries=0,max_urls_per_association=1,max_unique_urls=1,anchors=[])
        lead=[dict(task_id=tid,alternative="Provider X",urls=[A])]
        run=start_tool_choice(req,[],p,impls,[],directives=lead,options=opts,
                              source_reader=Reader({A:"10–"+TERM}))["round"]
        ns=notes(run);ns[0]["quote"]=TERM
        done=complete(run,ns,recheck_by="2027-01-01T00:00:00Z")
        req,waves=done["next_request"],done["waves"]
        rid=ns[0]["review_id"]
        mapped=map_tool_choice_context(req,waves,p,impls,[],[dict(review_id=rid,scope_match="MATCHED_CONTEXT")])["mappings"]
        measures=[dict(criterion="quoted_pricing",basis=BASIS,baseline="Manual checklist")]
        obs=[dict(criterion="quoted_pricing",alternative="Provider X",review_id=rid,basis=BASIS,value="12.50")]
        policy=dict(objective=req["scope"]["objective"],constraints=[dict(criterion="quoted_pricing",basis=BASIS,operator="AT_MOST",threshold="10")])
        with self.assertRaises(ValueError):compare_tool_terms(req,waves,p,impls,mapped,measures,obs,policy)
        with self.assertRaises(ValueError):start_tool_choice(req,waves,p,impls,mapped,directives=[],options=opts,
                terms=dict(measures=measures,observations=obs,policy=policy))
        held=compare_tool_terms(req,waves,p,impls,mapped,measures,[],policy)
        row=next(r for r in held["numeric_priority"]["queue"] if r["criterion"]["key"]=="quoted_pricing" and r["alternative"]=="Provider X")
        self.assertEqual(row["route"],"RESOLVE_DECISIVE_EVIDENCE")
        self.assertFalse(held["execution_authorized"])


if __name__=="__main__":unittest.main()
