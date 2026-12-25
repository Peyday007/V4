"""Controlled negative checks from actual working-capital declaration variants."""
import unittest
import plan_integration as p
import investigation, qualification, test_objective_fit_packet
from test_plan_integration import invoke
from test_source_role_translation import claim
from test_plan_review_response import shaped

class SourceCapitalBalance(unittest.TestCase):
    def test_explicit_tied_up_cash_not_cost_even_if_source_labels_cost_or_assumption(self):
        # The labels/meanings are actual retained source variants; the
        # formula/context used here is a controlled diagnostic, not evidence.
        cases=[
            ('working_capital_need','cost','cash needed to bridge the period between data preparation and receipt of payment'),
            ('working_capital','cost','Funds needed to cover the time lag between student payment and tutor payout'),
            ('working_capital_needed','cost','Cash required to bridge the 30-day payment lag'),
            ('working_capital','assumption','Financing needed to cover the time between sale and weekly payout'),
        ]
        for name,role,meaning in cases:
            with self.subTest(name=name,role=role):
                row=dict(name=name,role=role,meaning=meaning,finding_ids=[])
                formulas=dict(revenue='unit_receipt',direct_costs=name,contribution='unit_receipt - '+name)
                source=p.source_term_manifest(dict(inputs=[row],**formulas),None,[])['terms'][name]
                result={}
                p.restrict_source_mapping(result,name,source,['cost_per_sale','fee_rate'],formulas)
                self.assertEqual(result.get('allowed_local_terms'),[])
                self.assertEqual(result['source_mapping_basis'],'CAPITAL_BALANCE_NOT_INCOME_OR_EXPENSE')
                # Even if it has been given an exact monetary amount and
                # incorrectly called a direct cost, no scalar fast path.
                packet={'model':dict(inputs=[dict(name='unit_receipt',role='revenue',finding_ids=[]),dict(row,role='cost')],**formulas),
                        'computed':{'known':{'unit_receipt':[100,100],name:[20,20]}}}
                self.assertIsNone(p.scalar_components(packet))

    def test_full_request_rejects_balance_as_local_money_and_preserves_unknown(self):
        s,_,proposal,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
        d=s['investigations']['dossiers']['freight'][-1]
        d['model']['inputs'].append(dict(name='working_capital_needed',role='cost',low=None,high=None,
                                           meaning='Cash required to bridge the payment lag',finding_ids=[]))
        d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
        packet=qualification.review_packets(s)[0]
        proposal['gb2_binding']['packet_fingerprint']=packet['fingerprint']
        for complex in (False,True):
            if complex:proposal.update(acquisition_cost_per_contact=1,acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
            binding=invoke(s,[proposal],g)['proposals'][0]['gb2_binding']
            req=binding['source_to_local_translation_request' if complex else 'objective_fit_review_request']
            for local in ('price','cost_per_sale','fee_rate','setup_cost'):
                out=p.validate_plan_review_response(req,claim(req,'working_capital_needed',local))
                self.assertFalse(out['valid_response'],(complex,local,out))
                self.assertFalse(out['execution_authorized'])
            self.assertTrue(p.validate_plan_review_response(req,shaped(req))['valid_response'])
            self.assertEqual(req['review_response_schema']['checks']['source:working_capital_needed']['allowed_local_terms'],[])

    def test_financing_charge_not_misclassified_as_balance(self):
        for name,meaning in [('working_capital_cost_per_load','Interest cost on working-capital amount'),
                             ('working_capital','Verified paid interest expense on working capital'),
                             ('working_capital_need','Actual invoiced financing fee, not tied-up balance')]:
            self.assertIsNone(p.source_non_cash_basis(name,{'role':'cost','meaning':meaning}))

if __name__=='__main__':unittest.main()
