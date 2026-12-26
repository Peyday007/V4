"""Synthetic explicit payer-role negative evidence and positive review-only controls."""
import copy
import unittest
import investigation as inv
import qualification as qual
from test_investigation import finding


def quote(key, text, value=None):
    # Synthetic controlled source clauses, not real receipts nor authorizations.
    row = dict(finding(key, text, value, value),
               url="https://controlled.example/receipt/"+key, supports="economics")
    return row


def model_and_findings(sources, amount, meaning="entrant fee per delivery", role="revenue"):
    held = sources + [
        quote("cost","The entrant paid $5 per completed delivery including fulfillment acquisition payment overhead obligations.",5),
        quote("demand","The entrant completed and was paid for 12 delivery jobs."),
        quote("acquisition","The entrant acquired paying customers through direct referrals."),
        quote("timing","Payment is due within 2 days following an accepted delivery."),
        quote("obligation","A driver must maintain liability insurance for every delivery."),
    ]
    m = {"unit":"one completed delivery","revenue":"price","direct_costs":"cost",
         "contribution":"price - cost","inputs":[
             {"name":"price","role":role,"meaning":meaning,"low":amount,"high":amount,
              "finding_ids":[x["id"] for x in sources] if amount is not None else []},
             {"name":"cost","role":"cost","low":5,"high":5,"finding_ids":["cost"]}],
         "covers":{k:["cost"] for k in inv.GENERAL_PARTS},
         "support":{k:{"established":True,"finding_ids":[i],"reads":"Controlled evidence."}
                    for k,i in [("demand","demand"),("acquisition","acquisition"),
                                ("cash_timing","timing"),("obligations","obligation")]},
         "blocker":None}
    return m,held


def packet(m,held):
    frame={"business":"Controlled independent delivery operator","customer":"Sender",
           "job":"one completed delivery","reached_by":"direct referrals"}
    d={"version":inv.VERSION,"economic_profile":"transaction_specific","frame":frame,
       "model":m,"findings":held,"challenge":{"errors":[],"fatal":False},"verdict":"READY_TO_COMPARE"}
    d["challenge_fingerprint"]=inv.decision_fingerprint(m,held,frame,None)
    state={"investigations":{"candidates":{"controlled-delivery":{"origin":"existing_ledger"}},
                             "dossiers":{"controlled-delivery":[d]},"standing":{}}}
    return qual.review_packets(state)


def mixed(key="mixed", gross=120, payout=12):
    return quote(key, f"The sender paid ${gross} to the platform for each completed delivery. The entrant received only ${payout} per delivery.", gross)


class ExplicitPayerReceiptScope(unittest.TestCase):
    def test_explicit_platform_charge_is_not_entrant_receipt(self):
        m,held=model_and_findings([mixed()],120)
        original=copy.deepcopy(held)
        got=inv.compute(m,held)
        self.assertEqual(got["unknown"],["price"])
        self.assertIsNone(got["worst"])
        self.assertIn("price",got["scope_issues"])
        self.assertEqual(packet(m,held),[])
        self.assertEqual(held,original)

    def test_unrelated_aggregate_amount_cannot_corroborate_other_payee(self):
        m,held=model_and_findings([mixed(),quote("metric","Revenue increased $120 million last year.",120)],120)
        got=inv.compute(m,held)
        self.assertIsNone(got["worst"])
        self.assertEqual(packet(m,held),[])

    def test_exact_shared_unit_wording(self):
        source=quote("shared","The sender paid $120 to the platform; the entrant received $12 for the same completed delivery.",120)
        m,held=model_and_findings([source],120)
        self.assertIn("price",inv.compute(m,held).get("scope_issues",{}))
        self.assertEqual(packet(m,held),[])
        m,held=model_and_findings([source],12)
        self.assertEqual(inv.compute(m,held)["worst"],7)
        p=packet(m,held)
        self.assertEqual(len(p),1)
        self.assertFalse(p[0]["independently_verified"])

    def test_implicit_unit_or_qualified_shared_leg_is_not_inferred(self):
        for text in (
            "The sender paid $120 to the platform; the entrant received $12 per delivery.",
            "The sender paid $120 to the platform; the entrant received $12 for the same completed delivery in tips.",
            "The sender paid $120 to the platform; the entrant received $12 for the same completed delivery. Another employer paid $108.",
        ):
            m,held=model_and_findings([quote("ambiguous",text,120)],120)
            self.assertNotIn("price",inv.compute(m,held).get("scope_issues",{}))
            self.assertTrue(all(not p["independently_verified"] for p in packet(m,held)))

    def test_other_unit_receipt_does_not_corroborate(self):
        m,held=model_and_findings([mixed(),quote("other-unit","The entrant received $120 per order.",120)],120)
        self.assertIsNone(inv.compute(m,held)["worst"])
        self.assertEqual(packet(m,held),[])

    def test_alternate_explicit_payer_word_order(self):
        m,held=model_and_findings([quote("variant","The customer paid the platform $120.00 per delivery; the entrant received $12.00 per delivery.",120)],120)
        self.assertIn("price",inv.compute(m,held).get("scope_issues",{}))
        self.assertEqual(packet(m,held),[])

    def test_qualified_subpayment_and_additional_receipt_do_not_trigger(self):
        for text in (
            "The sender paid $120 to the platform per delivery. The entrant received $12 per delivery in tips.",
            "The sender paid $120 to the platform per delivery. The entrant received $12 per delivery. Another employer paid the entrant $108 for each delivery.",
        ):
            with self.subTest(text=text):
                m,held=model_and_findings([quote("split",text,120)],120)
                got=inv.compute(m,held)
                self.assertNotIn("price",got.get("scope_issues",{}))
                self.assertTrue(all(not p["independently_verified"] for p in packet(m,held)))

    def test_correct_explicit_payout_still_review_only(self):
        m,held=model_and_findings([mixed()],12)
        got=inv.compute(m,held)
        self.assertEqual(got["worst"],7)
        p=packet(m,held)
        self.assertEqual(len(p),1)
        self.assertFalse(p[0]["independently_verified"])

    def test_separate_matching_receipt_not_discarded(self):
        m,held=model_and_findings([mixed(),quote("receipt","The entrant received $120 per completed delivery.",120)],120)
        got=inv.compute(m,held)
        self.assertEqual(got["worst"],115)
        p=packet(m,held)
        self.assertEqual(len(p),1)
        self.assertFalse(p[0]["independently_verified"])

    def test_ambiguous_unpublished_payout_remains_unknown(self):
        m,held=model_and_findings([quote("unknown","The sender paid $120 to the platform per delivery. The entrant received an unspecified payout per delivery.",120)],None)
        got=inv.compute(m,held)
        self.assertEqual(got["unknown"],["price"])
        self.assertIsNone(got["worst"])
        self.assertEqual(packet(m,held),[])

    def test_buyer_gross_can_remain_formula_base_not_own_receipt(self):
        m,held=model_and_findings([mixed()],120,"sender gross payment to platform per delivery, not entrant revenue")
        m["inputs"].append({"name":"share","role":"rate","low":.1,"high":.1,"meaning":"fraction of buyer payment","finding_ids":["share"]})
        held.append(dict(quote("share","The entrant receives 10% of the buyer payment per delivery.",.1),unit="fraction"))
        m.update(revenue="price * share",contribution="price * share - cost")
        self.assertEqual(inv.compute(m,held)["worst"],7)

    def test_projected_split_does_not_override_good_nonprojected_evidence(self):
        projected=dict(mixed(),basis="projection")
        matched=quote("matched","The entrant received $120 for one completed delivery.",120)
        m,held=model_and_findings([projected,matched],120)
        self.assertEqual(inv.compute(m,held)["worst"],115)

    def test_different_unit_or_recipient_not_inferred(self):
        m,held=model_and_findings([quote("unclear","The customer paid $120 to the platform per order. The entrant received $12 per delivery.",120)],120)
        # Different unit; do not assert a deterministic contradiction or truth.
        got=inv.compute(m,held)
        self.assertNotIn("price",got.get("scope_issues",{}))
        self.assertTrue(all(not p["independently_verified"] for p in packet(m,held)))

if __name__=="__main__":
    unittest.main()
