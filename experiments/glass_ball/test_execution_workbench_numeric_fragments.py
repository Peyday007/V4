"""Synthetic lexical binding regressions, not commercial price evidence."""
import unittest
from test_execution_workbench_numeric import case,BASIS
from test_execution_workbench_priority_value import fixture,rows,TIME
from execution_workbench_numeric import compare,extract_numeric_observations
from execution_workbench_priority_value import prioritize
from execution_workbench_sources import collect
from test_execution_workbench_sources import Reader,A,B


def extraction(args):
    return extract_numeric_observations(*args[:-1])


def replace_owned(args, body):
    q,old,_,_,m,_,obs=args
    d=old[0]["directives"]
    c=collect(q,d,reader=Reader({A:body,B:"9.25 USD per eligible unit per month"}))
    bodies={p["url"]:p["text"] for p in c["pages"]}
    notes=[dict(review_id=x["review_id"],quote=bodies[x["url"]],classification="SUPPORTS_CONTEXT",
                claim="Synthetic scoped term",decision_effect="Independent review") for x in c["review_items"]]
    args[1]=[dict(request=q,directives=d,collection=c,notes=notes,
                  expected_fingerprint=c["collection_fingerprint"],recheck_by=old[0]["recheck_by"])]
    for item in c["review_items"]:
        for link in m:
            if link["alternative"]==item["alternative"]:link["review_ids"]=[item["review_id"]]
        for row in obs:
            if row["alternative"]==item["alternative"]:row["review_id"]=item["review_id"]
    return c


class NumericFragments(unittest.TestCase):
    def test_numeric_fragments_cannot_bind_as_standalone_scalars(self):
        basis=" USD per eligible unit per month"
        for text in ("10–12.50","10—12.50","10/12.50","10 / 12.50","− 12.50",
                     "1\u202f12.50","1 12.50","10 - 12.50","10 to 12.50","10 × 12.50","1’12.50","1٬12.50","1٫12.50","1，12.50","10 to about 12.50","10 up to 12.50","10=12.50"):
            with self.subTest(text=text):
                args=case(a=text+basis)
                with self.assertRaises(ValueError):
                    compare(*args)
                out=extraction(args)
                self.assertEqual(out["cells"][0]["literal_candidates"],[])
                self.assertIn("AMBIGUOUS_NUMERIC_LITERAL",out["comparison"]["comparisons"][0]["cells"][0]["local_reasons"])

    def test_compound_basis_suffix_does_not_bind_shorter_period(self):
        for suffix in ("/year"," / year","–year"," – year"," per year"," or year"," and year"):
            with self.subTest(suffix=suffix):
                args=case(a="12.50 USD per eligible unit per month"+suffix)
                with self.assertRaises(ValueError):compare(*args)
                self.assertEqual(extraction(args)["comparison"]["comparisons"][0]["differences"],[])

    def test_exact_scalar_with_other_ambiguous_term_is_held_not_silently_kept(self):
        args=case(a="12.50 USD per eligible unit per month; alternate 10–15.00 USD per eligible unit per month")
        out=compare(*args)["comparisons"][0]
        self.assertEqual(out["differences"],[])
        self.assertIsNone(out["cells"][0]["local_quote_value_for_triage"])
        self.assertIn("AMBIGUOUS_NUMERIC_LITERAL",out["cells"][0]["local_reasons"])
        ex=extraction(args)
        self.assertEqual(ex["cells"][0]["literal_candidates"][0]["value"],"12.50")
        self.assertEqual(ex["cells"][0]["status"],"AMBIGUOUS_LITERAL_CONTEXT")

    def test_ambiguous_term_does_not_defer_other_decisive_work(self):
        args,policy=fixture()
        replace_owned(args,"10–12.50 USD per eligible unit per month")
        args[6]=[o for o in args[6] if o["alternative"]!="Owned"]
        r=rows(prioritize(*args,policy))
        self.assertEqual(r["charge","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
        self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertFalse(r["time","Owned"]["conditionally_nondecisive"])

    def test_ambiguous_other_constraint_is_not_deferred_by_exact_breach(self):
        args,policy=fixture()
        c=replace_owned(args,"12.50 USD per eligible unit per month; 3–7 minutes per eligible unit per month")
        row=next(x for x in c["review_items"] if x["alternative"]=="Owned")
        args[4].append(dict(criterion="time",alternative="Owned",review_ids=[row["review_id"]],scope_match="MATCHED_CONTEXT"))
        r=rows(prioritize(*args,policy))
        self.assertEqual(r["charge","Owned"]["route"],"VERIFY_CONDITIONAL_BLOCKER")
        self.assertEqual(r["time","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")

    def test_valid_exact_numbers_signed_and_normal_punctuation(self):
        for text,value in (("Fee: 12.50","12.50"),("Fee = 12.50","12.50"),("Fee=12.50","12.50"),("Fee =12.50","12.50"),("Fee -12.50","-12.50"),
                           ("Option 2: 12.50","12.50"),("Item 2\n12.50","12.50")):
            with self.subTest(text=text):
                args=case(a=text+" USD per eligible unit per month")
                args[-1][0]["value"]=value
                self.assertEqual(compare(*args)["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

    def test_unmapped_parent_range_is_a_relevance_candidate_not_suppressed(self):
        args=list(case())
        other=dict(args[1][0]["directives"][0],urls=["https://third.example/terms"])
        body="Fixture range 10–12.50 USD per eligible unit per month"
        c=collect(args[0],[other],reader=Reader({other["urls"][0]:body}))
        x=c["review_items"][0]
        note=dict(review_id=x["review_id"],quote=body,classification="SUPPORTS_CONTEXT",
                  claim="Synthetic second term",decision_effect="Review exact scope")
        args[1].append(dict(request=args[0],directives=[other],collection=c,notes=[note],
                            expected_fingerprint=c["collection_fingerprint"],recheck_by=args[1][0]["recheck_by"]))
        out=compare(*args)["comparisons"][0]["cells"][0]
        self.assertIsNone(out["local_quote_value_for_triage"])
        self.assertIn("UNMAPPED_COMPETING_NUMERIC_CONTEXT",out["local_reasons"])
        self.assertTrue(out["competing_parent_candidates"][0]["ambiguous_literal_fragments"])


if __name__=="__main__":
    unittest.main()
