"""Deterministic scan-work and whitespace equivalence, synthetic only."""
import unittest
from unittest.mock import patch
import execution_workbench_numeric as numeric
from test_execution_workbench_numeric import case
from test_execution_workbench_numeric_body_boundary import TERM


class NumericScanCost(unittest.TestCase):
    def test_exact_note_basis_scanned_once_per_invocation_not_once_per_consumer(self):
        args=case()
        with patch.object(numeric,"_scan_uncached",wraps=numeric._scan_uncached) as scan:
            out=numeric.extract_numeric_observations(*args[:-1])
            self.assertEqual(out["comparison"]["comparisons"][0]["status"],"CONDITIONAL_ARITHMETIC")
            self.assertEqual(scan.call_count,2)
            again=numeric.extract_numeric_observations(*args[:-1])
            self.assertEqual(again,out)
            self.assertEqual(scan.call_count,4)

    def test_same_body_different_quote_and_basis_not_cached_together(self):
        args=case(a=TERM+"; 9.25 USD per eligible unit per month")
        validated=numeric._validate_history(args[1])
        index=numeric._source_bodies(validated)
        note=validated[1][0][2]["reviewed"][0]
        basis=args[5][0]["basis"]
        with patch.object(numeric,"_scan_uncached",wraps=numeric._scan_uncached) as scan:
            self.assertEqual(numeric._scan_literal_amounts(note,basis,index)[0],["12.50","9.25"])
            self.assertEqual(numeric._scan_literal_amounts(dict(note,quote=TERM),basis,index)[0],["12.50"])
            self.assertEqual(numeric._scan_literal_amounts(note,dict(basis,period="per year"),index)[0],[])
            self.assertEqual(numeric._scan_literal_amounts(note,basis,index)[0],["12.50","9.25"])
            self.assertEqual(scan.call_count,3)

    def test_actual_whitespace_boundaries_and_internal_padding(self):
        for sep in (" ","\t","\v","\f","\u0085","\u00a0","\u2009","\u202f","\u2028","\u3000"):
            prefix="10"+sep; text=prefix+TERM
            self.assertEqual(numeric._boundary_reason(text,len(prefix),len(text)),"AMBIGUOUS_LEADING_NUMERIC_CONTEXT")
        for sep in ("\n","\r"):
            prefix="10"+sep
            self.assertIsNone(numeric._boundary_reason(prefix+TERM,len(prefix),len(prefix+TERM)))
        prefix="10 to about \n"
        self.assertEqual(numeric._boundary_reason(prefix+TERM,len(prefix),len(prefix+TERM)),"AMBIGUOUS_LEADING_NUMERIC_CONTEXT")
        prefix="A"+" "*10000+"B Fee: "
        self.assertIsNone(numeric._boundary_reason(prefix+TERM,len(prefix),len(prefix+TERM)))


if __name__=="__main__":unittest.main()
