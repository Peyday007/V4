"""Synthetic replay of legacy quote whitespace, not real commercial amounts."""
import copy
import unittest
from test_execution_workbench_numeric import case,BASIS
from execution_workbench_numeric import extract_numeric_observations,compare
from execution_workbench_sources import review
from execution_workbench_retention import merge_context

LITERAL="12.50 USD per eligible unit per month"

def extract(args):
    return extract_numeric_observations(*args[:-1])

def first(result):
    return result["cells"][0]

def pad(args,core=None):
    args=copy.deepcopy(args)
    note=args[1][0]["notes"][0]
    note["quote"]="\t\n  "+(note["quote"] if core is None else core)+" \n\t"
    return args

class LegacyQuoteCoreTests(unittest.TestCase):
    def test_previously_validated_padded_note_replays_with_exact_core_and_raw_history(self):
        args=case();padded=pad(args)
        req,waves,*_=padded;w=waves[0]
        r=review(req,w["directives"],w["collection"],w["notes"],expected_fingerprint=w["expected_fingerprint"])
        self.assertEqual(r["reviewed"][0]["quote"],w["notes"][0]["quote"])
        history=merge_context(req,waves);self.assertEqual(history["history"][0]["review"]["reviewed"][0]["quote"],w["notes"][0]["quote"])
        baseline=extract(args);result=extract(padded)
        self.assertEqual(result["observations"],baseline["observations"])
        self.assertEqual(result["comparison"]["comparisons"][0]["differences"],baseline["comparison"]["comparisons"][0]["differences"])
        self.assertEqual(compare(*padded)["comparisons"][0]["differences"],compare(*args)["comparisons"][0]["differences"])
        self.assertEqual(result["comparison"]["decision_challenge"]["retained_wave_history"],history["history"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["independent_review_authenticated"])

    def test_cropped_qualified_and_repeated_ambiguous_occurrences_stay_held(self):
        for body in ("up to "+LITERAL,LITERAL+". Another advertised maximum of "+LITERAL,
                     LITERAL+". Another quote from "+LITERAL):
            with self.subTest(body=body):
                args=case(a=body);padded=pad(args,LITERAL)
                result=extract(padded);row=first(result)
                self.assertEqual(row["status"],"AMBIGUOUS_LITERAL_CONTEXT")
                self.assertEqual(row["literal_candidates"],[])
                self.assertEqual(len(row["ambiguous_literal_fragments"]),1)
                fragment=row["ambiguous_literal_fragments"][0]
                raw=padded[1][0]["notes"][0]["quote"]
                self.assertEqual(raw[fragment["start"]:fragment["end"]],LITERAL)
                self.assertEqual(fragment["reason"],"AMBIGUOUS_ORIGINAL_BODY_BOUNDARY")
                self.assertEqual(result["comparison"]["comparisons"][0]["differences"],[])
                self.assertIsNone(result["comparison"]["comparisons"][0]["cells"][0]["local_quote_value_for_triage"])
                self.assertEqual(result["comparison"]["comparisons"][0]["cells"][1]["local_quote_value_for_triage"],"9.25")
                with self.assertRaisesRegex(ValueError,"amount and complete literal basis not found"):
                    compare(*padded)

    def test_raw_exact_quote_still_binds_and_capacity_of_core_occurrences_is_held(self):
        args=case();args[1][0]["notes"][0]["quote"]=" "+LITERAL+"."
        result=extract(args);self.assertEqual(first(result)["literal_candidates"][0]["value"],"12.50")
        body=". ".join([LITERAL]*129)
        held=extract(pad(case(a=body),LITERAL))
        self.assertEqual(first(held)["status"],"AMBIGUOUS_LITERAL_CONTEXT")
        self.assertEqual(first(held)["ambiguous_literal_fragments"][0]["reason"],"ORIGINAL_QUOTE_OCCURRENCE_CAPACITY")
        self.assertEqual(first(held)["literal_candidates"],[])

    def test_no_unvalidated_core_or_internal_whitespace_rewrite(self):
        args=pad(case(),LITERAL.replace(" USD","  USD"))
        with self.assertRaisesRegex(ValueError,"review requires an exact quote"):
            extract(args)

if __name__=="__main__":unittest.main()
