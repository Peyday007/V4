"""Controlled claims using captured source-label examples; not actual qualification."""
import copy
import unittest
import investigation
import qualification
import plan_integration as p
from test_startup_source_binding import startup_case
from test_plan_integration import invoke
from test_plan_review_response import shaped,fake_receipt

BLOCKED=[
    ('surety bond for license','Bond required for a basic installer or pumper license in Alabama.'),
    ('initial working‑capital reserve to cover the 30‑day AR gap',''),
    ('working_capital',''),('working_capital_needed',''),
    ('financing_rate',''),
    ('Venue reservation deposit (if required)','Deposit amount not provided in supplied data'),
    ('initial cash to launch the boutique (lease deposits, POS, cleaning supplies, etc.)',''),
    ('bond collateral or working capital',''),
]
EXPENSES=[
    ('pumper / installer license fee','Cost to obtain a basic septic-pumper license in Alabama.'),
    ('surety bond premium','Actual annual bond premium, not face amount.'),
    ('general liability insurance ($2 million coverage)','Actual insurance policy premium.'),
    ('working capital financing fee','Explicit incurred financing fee, not principal.'),
]

def request(label,meaning):
    state,proposal,g,_=startup_case()
    d=state['investigations']['dossiers']['freight'][-1]
    # The supplied $50 and source finding are controlled fixture data. Only
    # the declaration's label and meaning are varied, not actual receipts.
    d['model']['startup'][0].update(what=label,meaning=meaning)
    d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
    packet=qualification.review_packets(state)[0]
    proposal['gb2_binding']['packet_fingerprint']=packet['fingerprint']
    return invoke(state,[proposal],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']

def claimed(req,status='SUPPORTED'):
    response=shaped(req)
    actual=next(iter(req['review_response_schema']['checks']['startup:0']['candidate_finding_ids']))
    ref={'kind':'packet_finding','id':actual,'sha256':req['review_response_schema']['context_references']['packet_finding:'+actual]['sha256']}
    expense=fake_receipt('startup-expense')
    response['checks']['local:setup_cost'].update(status='SUPPORTED',reason='Controlled claimed local expense.',support_evidence=[expense],decisive_next_check=None)
    response['checks']['startup:0'].update(status=status,reason='Controlled claimed startup treatment.',support_evidence=[expense,ref],
        mapped_local_terms=['setup_cost'] if status=='SUPPORTED' else [],decisive_next_check=None)
    if status=='SUPPORTED':
        event=req['review_response_schema']['cash_allocation_contract']['complex_local']['events']['setup_cost']
        response['checks']['startup:0']['cash_allocations']=[dict(event_id='setup_cost',amount=event['amount'],receipt=expense,
            line_locator='lines:1-1',event_scope=copy.deepcopy(event['event_scope']))]
    return response

class StartupDimension(unittest.TestCase):
    def test_capital_deposits_rate_and_mixed_cash_cannot_be_claimed_as_expenses(self):
        for label,meaning in BLOCKED:
            with self.subTest(label=label):
                req=request(label,meaning)
                out=p.validate_plan_review_response(req,claimed(req))
                self.assertFalse(out['valid_response'])
                self.assertFalse(out['evidence_verified'])
                self.assertFalse(out['execution_authorized'])
                self.assertTrue(p.validate_plan_review_response(req,shaped(req))['valid_response'])
                na=p.validate_plan_review_response(req,claimed(req,'NOT_APPLICABLE'))
                self.assertTrue(na['valid_response'])
                self.assertFalse(na['evidence_verified'])

    def test_schema_cannot_be_relaxed_by_rehashing_and_stale_protocol_is_rejected(self):
        req=request(*BLOCKED[0]);bad=copy.deepcopy(req)
        bad['review_response_schema']['checks']['startup:0']['allowed_local_terms']=['setup_cost']
        bad['fingerprint']=p.fingerprint({k:v for k,v in bad.items() if k!='fingerprint'})
        self.assertFalse(p.validate_plan_review_response(bad,claimed(bad))['valid_response'])
        legacy=copy.deepcopy(req)
        legacy['protocol']='gb1_source_to_local_translation_review_v10'
        legacy['fingerprint']=p.fingerprint({k:v for k,v in legacy.items() if k!='fingerprint'})
        self.assertFalse(p.validate_plan_review_response(legacy,shaped(legacy))['valid_response'])

    def test_genuine_declared_fee_or_premium_remains_reviewable_not_verified(self):
        for label,meaning in EXPENSES:
            with self.subTest(label=label):
                req=request(label,meaning)
                out=p.validate_plan_review_response(req,claimed(req))
                self.assertTrue(out['valid_response'])
                self.assertFalse(out['evidence_verified'])
                self.assertFalse(out['execution_authorized'])
