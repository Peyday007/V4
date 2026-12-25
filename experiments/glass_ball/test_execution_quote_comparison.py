"""Conditional advertised-price arithmetic tests; no actual commercial outcomes."""
import copy
import unittest
from test_execution_intake import raw, sha, ledger
from execution_intelligence import ledger_research_intake, _fingerprint
try:
    import execution_quote_comparison as q
except ImportError:
    q = None


class QuoteComparison(unittest.TestCase):
    def setUp(self):
        self.b=raw(ledger())
        def source(id_,provider,excerpt):
            return {"id":id_,"provider":provider,"url":f"https://{provider}.example/pricing",
                    "excerpt":excerpt,"scope":"Controlled illustrative data only"}
        self.case={"protocol":"goal5_mailing_quote_context_v1","candidate":"venue",
            "ledger_sha256":sha(self.b),
            "intake_fingerprint":_fingerprint(ledger_research_intake(self.b,"venue",expected_ledger_sha256=sha(self.b))),
            "observed_at":"2026-12-25T13:00:00Z",
            "scope":{"size":"9x12","pieces":5000,"currency":"USD","route":"Unverified fixture routes"},
            "advertiser_price":{"cents":39700,"source_id":"advertiser","note":"Example, not paid"},
            "scenario_slot_counts":[6,7,8],"baseline_id":"bundle",
            "sources":[source("advertiser","advertiser","$397, 5,000 homes"),
                       source("bundle","a","5,000 for $2,999"),
                       source("alt","b","5,000 | $925.98 | $2,669.54"),
                       source("postage","usps","$0.26 per piece")],
            "alternatives":[
             {"id":"bundle","provider":"a","size":"9x12","pieces":5000,"variant":"FULL_SERVICE",
              "price":{"cents":299900,"source_id":"bundle"},"postage":None,
              "material":"14pt","scope_note":"No verified route",
              "unpriced":["tax"],"terms_context":["Unknown proof deadline"]},
             {"id":"full","provider":"b","size":"9x12","pieces":5000,"variant":"FULL_SERVICE",
              "price":{"cents":266954,"source_id":"alt"},"postage":None,
              "material":"Unspecified","scope_note":"Different stock",
              "unpriced":["tax"],"terms_context":["No individual delivery proof"]},
             {"id":"print","provider":"b","size":"9x12","pieces":5000,"variant":"PRINT_ONLY",
              "price":{"cents":92598,"source_id":"alt"},"postage":{"cents":26,"source_id":"postage"},
              "material":"Unspecified","scope_note":"Different stock",
              "unpriced":["tax","shipping","bundling","paperwork","dropoff"],"terms_context":["Owner labor unknown"]}]}

    def run_case(self,case=None, digest=None):
        self.assertIsNotNone(q,"conditional supplier comparison missing")
        b=raw(self.case if case is None else case)
        return q.compare(self.b,b,expected_ledger_sha256=sha(self.b),expected_case_sha256=digest or sha(b))

    def test_subtotals_and_headroom_are_conditional_not_net_cash(self):
        r=self.run_case()
        a={x["id"]:x for x in r["alternatives"]}
        self.assertEqual([a[i]["advertised_subtotal_cents"] for i in ("bundle","full","print")],
                         [299900,266954,222598])
        self.assertEqual([a[i]["outlay_difference_vs_baseline_cents"] for i in ("bundle","full","print")],
                         [0,-32946,-77302])
        self.assertEqual([a[i]["cost_only_minimum_slots"] for i in ("bundle","full","print")],[8,7,6])
        self.assertEqual([a[i]["scenarios"][-1]["remainder_before_unpriced_costs_cents"] for i in ("bundle","full","print")],
                         [17700,50646,95002])
        self.assertEqual(a["print"]["separate_postage_cents"],130000)
        self.assertIn("shipping",a["print"]["unpriced_costs"])
        self.assertFalse(r["exact_scope_comparability_proven"])
        self.assertIsNone(r["actual_cleared_net_cash"])
        self.assertIsNone(r["selected_alternative"])
        self.assertFalse(r["execution_authorized"])

    def test_double_counting_included_postage_is_refused(self):
        c=copy.deepcopy(self.case)
        c["alternatives"][0]["postage"]={"cents":26,"source_id":"postage"}
        with self.assertRaises(ValueError):self.run_case(c)

    def test_different_quantity_or_size_is_not_silently_compared(self):
        for key,value in [("pieces",2500),("size","6x11")]:
            c=copy.deepcopy(self.case);c["alternatives"][0][key]=value
            with self.assertRaises(ValueError):self.run_case(c)

    def test_quote_amount_or_provider_substitution_refused(self):
        for field,value in [("cents",266955),("source_id","bundle")]:
            c=copy.deepcopy(self.case);c["alternatives"][1]["price"][field]=value
            with self.assertRaises(ValueError):self.run_case(c)

    def test_print_only_missing_postage_or_owner_obligations_refused(self):
        for field,value in [("postage",None),("unpriced",["shipping"])]:
            c=copy.deepcopy(self.case);c["alternatives"][2][field]=value
            with self.assertRaises(ValueError):self.run_case(c)

    def test_changed_case_digest_or_ledger_binding_refused(self):
        with self.assertRaises(ValueError):self.run_case(digest="0"*64)
        c=copy.deepcopy(self.case);c["intake_fingerprint"]="0"*64
        with self.assertRaises(ValueError):self.run_case(c)

    def test_reference_scope_and_common_unpriced_costs_preserved(self):
        r=self.run_case()
        self.assertEqual(len(r["retained_source_references"]),2)
        self.assertEqual(len(r["all_levers"]),19)
        for a in r["alternatives"]:
            for cost in ("acquisition","design","payment_fees","refunds_reprints","human_minutes"):
                self.assertIn(cost,a["unpriced_costs"])
            self.assertIn("terms_context",a)
        self.assertFalse(r["source_admission_authenticated"])
