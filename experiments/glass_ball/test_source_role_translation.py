"""Controlled mapping probes; actual failed source declarations replayed separately."""
import copy, unittest
import investigation, qualification
import plan_integration as p
from test_objective_fit_packet import ObjectiveFitPacket
from test_plan_integration import invoke
from test_plan_review_response import shaped, fake_receipt
from test_investigation import finding


def role_case(complex=True):
    s,_,proposal,g=ObjectiveFitPacket().feasible()
    d=s['investigations']['dossiers']['freight'][-1]
    d['findings'].append(dict(finding('remittance','Shippers take 30 to 90 days to remit payment.',30,90),unit='days'))
    d['model']['inputs'].extend([
        dict(name='cash_conversion_days',role='rate',low=30,high=90,finding_ids=['remittance'],meaning='Observed shipper payment window for freight brokers'),
        dict(name='carrier_payment_days',role='rate',low=None,high=None,finding_ids=[],meaning='Typical days a broker pays a carrier after load acceptance'),
        dict(name='working_capital_amount_per_load',role='quantity',low=None,high=None,finding_ids=[],meaning='Dollar amount tied up during cash-conversion gap'),
    ])
    d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
    packet=qualification.review_packets(s)[0]
    proposal['gb2_binding']['packet_fingerprint']=packet['fingerprint']
    if complex:
        proposal.update(acquisition_cost_per_contact=1,acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
    binding=invoke(s,[proposal],g)['proposals'][0]['gb2_binding']
    return binding['source_to_local_translation_request' if complex else 'objective_fit_review_request']


def claim(req,source,local):
    res=shaped(req);schema=req['review_response_schema']
    receipt=fake_receipt('local-'+local)
    res['checks']['local:'+local].update(status='SUPPORTED',reason='Controlled local claim.',decisive_next_check=None,support_evidence=[receipt])
    key='source:'+source
    refs=[receipt]+[dict(kind='packet_finding',id=x,sha256=schema['context_references']['packet_finding:'+x]['sha256']) for x in schema['checks'][key]['candidate_finding_ids']]
    res['checks'][key].update(status='SUPPORTED',reason='Controlled source mapping claim.',decisive_next_check=None,support_evidence=refs,mapped_local_terms=[local])
    return res


class SourceRoleTranslation(unittest.TestCase):
    def test_time_and_principal_cannot_be_monetary_equivalence(self):
        for complex in (True,False):
            req=role_case(complex)
            for source in ('cash_conversion_days','carrier_payment_days','working_capital_amount_per_load'):
                for local in ('price','cost_per_sale','fee_rate'):
                    with self.subTest(complex=complex,source=source,local=local):
                        out=p.validate_plan_review_response(req,claim(req,source,local))
                        self.assertFalse(out['valid_response'])
                        self.assertFalse(out['evidence_verified'])
            self.assertFalse(p.validate_plan_review_response(req,claim(req,'carrier_payment_days','collection_days'))['valid_response'])
            self.assertTrue(p.validate_plan_review_response(req,claim(req,'cash_conversion_days','collection_days'))['valid_response'])
            self.assertTrue(p.validate_plan_review_response(req,shaped(req))['valid_response'])

    def test_derived_rates_and_quantities_have_correct_money_side(self):
        # Controlled expression diagnostics, not a qualified economic model.
        def descriptor(name,role,formulas):
            model=dict(inputs=[dict(name=name,role=role,meaning=name,finding_ids=[])],**formulas)
            source=p.source_term_manifest(model,None,[])["terms"][name]
            out={}
            p.restrict_source_mapping(out,name,source,["cost_per_sale","fee_rate"],formulas)
            return out
        formulas=dict(revenue="unit_rate * units",direct_costs="processor_rate * sales_amount",
                      contribution="unit_rate * units - processor_rate * sales_amount")
        for name in ("unit_rate","units"):
            out=descriptor(name,"rate" if name=="unit_rate" else "quantity",formulas)
            self.assertNotIn("price",out["forbidden_local_terms"])
            self.assertIn("cost_per_sale",out["forbidden_local_terms"])
        out=descriptor("processor_rate","rate",formulas)
        self.assertIn("price",out["forbidden_local_terms"])
        self.assertNotIn("cost_per_sale",out["forbidden_local_terms"])
        out=descriptor("processor_rate","rate",dict(formulas,direct_costs="processor_rate"))
        self.assertIn("cost_per_sale",out["forbidden_local_terms"])
        out=descriptor("working_capital_amount_per_load","quantity",dict(formulas,revenue="working_capital_amount_per_load * units"))
        self.assertEqual(out["allowed_local_terms"],[])
        self.assertEqual(p.source_non_cash_basis("cash_conversion_days",{"meaning":"Days between carrier payment and shipper collection"}),"CASH_CONVERSION_GAP_NOT_MODELED_AS_COLLECTION")

if __name__=='__main__':unittest.main()
