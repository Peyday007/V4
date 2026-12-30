"""Synthetic sign ambiguity fixtures; no actual commercial terms."""
import unittest
from test_execution_workbench_numeric import case
from test_execution_workbench_numeric_fragments import replace_owned
from test_execution_workbench_priority_value import fixture, rows
from execution_workbench_numeric import compare, extract_numeric_observations
from execution_workbench_priority_value import prioritize

TERM = "12.50 USD per eligible unit per month"

class AccountingSignBoundary(unittest.TestCase):
    def test_unsigned_accounting_wrappers_and_direction_markers_do_not_supply_positive_scalar(self):
        for body in ("Fee reversal ("+TERM+")", "Fee reversal ( "+TERM+" )",
                     "Fee adjustment ["+TERM+"]", "Fee adjustment "+TERM+" CR",
                     "Fee adjustment "+TERM+" DR", "Fee adjustment CR "+TERM,
                     "Fee adjustment DR "+TERM, "Fee reversal (\n"+TERM+"\n)",
                     "Fee reversal (\r\n"+TERM+")", "Fee adjustment "+TERM+" (CR)",
                     "Fee adjustment "+TERM+", DR", "CR: "+TERM, "(DR) "+TERM,
                     "Fee reversal （"+TERM+"）"):
            with self.subTest(body=body):
                args=case(a=body)
                with self.assertRaises(ValueError):
                    compare(*args)
                result=extract_numeric_observations(*args[:-1])
                cell=result["cells"][0]
                self.assertEqual(cell["literal_candidates"],[])
                self.assertEqual(cell["ambiguous_literal_fragments"][0]["reason"],
                                 "AMBIGUOUS_ACCOUNTING_SIGN_CONTEXT")
                self.assertEqual(result["comparison"]["comparisons"][0]["differences"],[])

    def test_cropped_quote_cannot_hide_accounting_sign_context(self):
        for body in ("Fee reversal ("+TERM+")", "Fee adjustment "+TERM+" CR",
                     "Fee adjustment DR "+TERM, "Fee reversal (\n"+TERM+"\n)",
                     "Fee adjustment "+TERM+" (CR)", "CR: "+TERM):
            with self.subTest(body=body):
                args=case(a=body)
                args[1][0]["notes"][0]["quote"]=TERM
                with self.assertRaises(ValueError):
                    compare(*args)
                cell=extract_numeric_observations(*args[:-1])["cells"][0]
                self.assertEqual(cell["literal_candidates"],[])
                self.assertEqual(cell["ambiguous_literal_fragments"][0]["reason"],
                                 "AMBIGUOUS_ORIGINAL_BODY_BOUNDARY")

    def test_accounting_sign_does_not_create_false_blocker_or_defer_other_consequential_work(self):
        args,policy=fixture()
        replace_owned(args,"Fee reversal ("+TERM+")")
        with self.assertRaises(ValueError):
            prioritize(*args,policy)
        args[6]=[o for o in args[6] if o["alternative"]!="Owned"]
        r=rows(prioritize(*args,policy))
        self.assertEqual(r["charge","Owned"]["route"],"RESOLVE_DECISIVE_EVIDENCE")
        self.assertEqual(r["time","Owned"]["route"],"RETRIEVE_DECISIVE_CONTEXT")
        self.assertFalse(r["time","Owned"]["conditionally_nondecisive"])

    def test_ordinary_scalar_and_unrelated_parentheses_or_marker_remain_available(self):
        for body in ("Fee (fixed): "+TERM, "Fee: "+TERM+" (billing terms)",
                     "Fee: "+TERM+"; CR department", "Fee: "+TERM+" DRIFT"):
            with self.subTest(body=body):
                args=case(a=body)
                self.assertEqual(compare(*args)["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")

if __name__=="__main__":unittest.main()
