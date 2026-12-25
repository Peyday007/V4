"""Only synthetic quoted terms; no claim of actual prices or outcome."""
import copy
import unittest
from test_execution_workbench_sources import inputs, Reader, A, B
from execution_workbench_sources import collect

BASIS = {"unit": "currency", "currency": "USD", "denominator": "per eligible unit", "period": "per month"}


def case(a="12.50 USD per eligible unit per month", b="9.25 USD per eligible unit per month"):
    req, ds = inputs()
    ds = ds[:2]
    body = {A: "Fixture A terms: " + a + ".", B: "Fixture B terms: " + b + "."}
    collection = collect(req, ds, reader=Reader(body))
    notes = [{"review_id": x["review_id"], "quote": body[x["url"]], "classification": "SUPPORTS_CONTEXT",
              "claim": "Synthetic advertised term", "decision_effect": "Recheck before selection"}
             for x in collection["review_items"]]
    waves = [{"request": req, "directives": ds, "collection": collection, "notes": notes,
              "expected_fingerprint": collection["collection_fingerprint"], "recheck_by": "2027-01-01T00:00:00Z"}]
    criteria = [{"key": "charge", "question": "Compare stated charge", "matched_basis": "Same eligible unit and month",
                 "decision_consequence": "Clarify expense, not profitability"}]
    mappings = [{"criterion": "charge", "alternative": x["alternative"], "review_ids": [x["review_id"]],
                 "scope_match": "MATCHED_CONTEXT"} for x in collection["review_items"]]
    measures = [{"criterion": "charge", "basis": BASIS, "baseline": "Owned"}]
    observations = [{"criterion": "charge", "alternative": x["alternative"], "review_id": x["review_id"],
                     "basis": BASIS, "value": "12.50" if x["url"] == A else "9.25"}
                    for x in collection["review_items"]]
    return req, waves, ds[0]["task_id"], criteria, mappings, measures, observations


class NumericTests(unittest.TestCase):
    def test_exact_difference_only_no_winner(self):
        from execution_workbench_numeric import compare
        r = compare(*case())
        result = r["comparisons"][0]
        self.assertEqual(result["status"], "CONDITIONAL_ARITHMETIC")
        self.assertEqual(result["differences"], [{"alternative": "Owned", "value": "12.50", "difference_vs_baseline": "0.00"},
                                                {"alternative": "Authorized brokerage", "value": "9.25", "difference_vs_baseline": "-3.25"}])
        self.assertIsNone(r["selected_alternative"])
        self.assertFalse(r["execution_authorized"])
        self.assertFalse(r["independent_review_authenticated"])
        self.assertFalse(r["actual_outcome_proven"])

    def test_different_currency_period_or_denominator_stays_unresolved(self):
        from execution_workbench_numeric import compare
        for fragment, key, replacement in [
            ("9.25 EUR per eligible unit per month", "currency", "EUR"),
            ("9.25 USD per eligible unit per year", "period", "per year"),
            ("9.25 USD per completed unit per month", "denominator", "per completed unit")]:
            args = case(b=fragment)
            args[-1][1]["basis"] = dict(BASIS, **{key: replacement})
            result = compare(*args)["comparisons"][0]
            self.assertEqual(result["status"], "UNRESOLVED")
            self.assertEqual(result["differences"], [])
            self.assertIn("BASIS_MISMATCH", result["cells"][1]["reasons"])

    def test_numbers_are_not_substrings_or_unbound_claims(self):
        from execution_workbench_numeric import compare
        for a in ["112.50 USD per eligible unit per month", "-12.50 USD per eligible unit per month",
                  "1,12.50 USD per eligible unit per month", "12.50 USD per eligible unit per monthlong"]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                compare(*case(a=a))
        args = case()
        args[-1][0]["value"] = 12.50
        with self.assertRaises(ValueError):
            compare(*args)
        args = case()
        args[-1][0]["review_id"] = args[-1][1]["review_id"]
        with self.assertRaises(ValueError):
            compare(*args)

    def test_missing_expired_contrary_and_mismatch_no_arithmetic(self):
        from execution_workbench_numeric import compare
        for state in ("missing", "expired", "contrary", "scope"):
            args = list(case())
            if state == "missing": args[-1].pop()
            if state == "expired": args[0] = dict(args[0], as_of="2027-02-01T00:00:00Z")
            if state == "contrary":
                w = copy.deepcopy(args[1][0]); w["notes"][0]["classification"] = "CONTRADICTS"
                args[1].append(w)
            if state == "scope": args[4][0]["scope_match"] = "MISMATCH"
            with self.subTest(state=state):
                self.assertEqual(compare(*args)["comparisons"][0]["differences"], [])

    def test_conflicting_values_no_arithmetic(self):
        from execution_workbench_numeric import compare
        args = case(a="12.50 USD per eligible unit per month or 14.00 USD per eligible unit per month")
        args[-1].append(dict(args[-1][0], value="14.00"))
        result = compare(*args)["comparisons"][0]
        self.assertEqual(result["differences"], [])
        self.assertIn("CONFLICTING_VALUES", result["cells"][0]["reasons"])

    def test_cli(self):
        from execution_workbench_cli import dispatch
        fields = ("request", "waves", "task_id", "criteria", "mappings", "measures", "observations")
        result = dispatch(dict(operation="compare_numeric", **dict(zip(fields, case()))))
        self.assertEqual(result["comparisons"][0]["status"], "CONDITIONAL_ARITHMETIC")
