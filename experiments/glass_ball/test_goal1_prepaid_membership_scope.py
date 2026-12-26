"""Exact retained wrong-unit quote plus scoped positive/authority controls."""
import unittest
import runtime

CANDIDATE='prepaid_event_access'
WRONG_QUOTE=("Additionally, during the second quarter of 2017, we held a selective marketing event to introduce IAW, the PDN China women’s networking business. "
             "In the third quarter of 2017, PDN China began to transact IAW memberships in China, ranging from RMB 20,000 to RMB 200,000 (Approximately $3,000 to $30,000 annual memberships).")

def scoped_claim(q):
    return {'quote':q,'url':'https://www.sec.gov/Archives/edgar/data/1546296/000149315218004258/form10-k.htm',
            'money_dimension':'pricing_margin','semantic_review':{'supported':True,'relevant':True,'dimension':'pricing_margin'},
            'intelligence_status':'money_knowledge'}

class PrepaidMembershipScope(unittest.TestCase):
    def test_actual_annual_membership_receipt_not_ticket_economics(self):
        row={'business_model':CANDIDATE,'mechanism':'service_unit_economics','public_discovery':True,
             'metadata_eligible':True,'topic_groups':(('event','ticket','venue','festival'),)}
        claim=scoped_claim(WRONG_QUOTE)
        self.assertFalse(runtime.candidate_facet_matches(row,claim))
        self.assertIn('annual memberships',claim['quote'])
        # Legitimate membership mechanism remains eligible; no publisher blacklist.
        self.assertTrue(runtime.candidate_facet_matches({'business_model':'annual_membership_sales','mechanism':'service_unit_economics'},claim))
    def test_same_source_actual_admission_evidence_and_explicit_mixed_unit_remain_subject_to_scope_review(self):
        row={'business_model':CANDIDATE,'mechanism':'service_unit_economics','public_discovery':True,
             'metadata_eligible':True,'topic_groups':(('event','ticket','venue','festival'),)}
        q='Our initial event was a paid event which generated revenue through paid event admission fees.'
        self.assertTrue(runtime.candidate_facet_matches(row,scoped_claim(q)))
        self.assertTrue(runtime.candidate_facet_matches(row,scoped_claim('The annual membership costs $200. Event admission tickets cost $25 each.')))
        self.assertTrue(runtime.candidate_facet_matches({'business_model':CANDIDATE,'mechanism':'service_unit_economics'},
                         scoped_claim('Days of the Week Hours Fee Monday - Thursday Half Day $70 Monday - Thursday Full Day $100')))
