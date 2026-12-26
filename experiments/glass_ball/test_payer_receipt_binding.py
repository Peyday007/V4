"""Controlled role/line claims only; no actual receipt or independent approval."""
import copy
import os
import unittest
from pathlib import Path
from plan_integration import fingerprint, validate_cash_allocations
from test_plan_integration import fixture,invoke
from test_payer_fixed_pilot import p,g
from test_payer_route import DIRECT,BORNE,ADVANCE
from test_plan_review_response import fake_receipt

def case(route=ADVANCE, **kw):
    state,packet,base=fixture()
    proposal=p(route, **kw)
    for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding'):proposal[k]=base[k]
    proposal['local_scope']={'currency':'USD','geography':'Michigan','as_of':'2026-12-25'}
    objective=g(objective_scope={'currency':'USD','geography':'Michigan','as_of':'2026-12-25','evidence_not_before':'2026-12-01'})
    return state,proposal,objective

def held(state,proposal,objective):
    r=invoke(state,[proposal],objective)
    assert r['gb2_integration']['selected_plan'] is None
    b=r['proposals'][0]['gb2_binding']
    assert not b['execution_authorized'] and 'protected_plan_review_request' not in b
    return b['payer_route_hold']['payer_route_evidence_contract']

def claims(contract):
    """Use existing complex local validator, not an actual review response."""
    a=contract['cash_allocation_contract']
    events=a['complex_local']['events'];checks={}
    for ev in events.values():
        k='local:'+ev['local_term']
        checks[k]={'status':'SUPPORTED','support_evidence':[],'cash_allocations':[]}
    cost={'status':'SUPPORTED','support_evidence':[],'cash_allocations':[]}
    checks['translation:costs']=cost
    for i,(eid,event) in enumerate(events.items(),1):
        r=fake_receipt(eid)
        cost['support_evidence'].append(r);checks['local:'+event['local_term']]['support_evidence'].append(r)
        cost['cash_allocations'].append(dict(event_id=eid,amount=event['amount'],receipt=r,line_locator=f'lines:{i}-{i}',event_scope=event['event_scope']))
    return {'cash_allocation_contract':a,'checks':{}},{'checks':checks}

class PayerReceiptBinding(unittest.TestCase):
    def test_role_specific_cash_events_and_distinct_vendor_principal(self):
        for route in (DIRECT,BORNE,ADVANCE):
            contract=held(*case(route));e=contract['cash_allocation_contract']['complex_local']['events']
            self.assertEqual(e['price']['event_scope']['economic_effect'],'OWN_EARNED_FEE')
            self.assertEqual(e['price']['amount'],'20')
            self.assertEqual(e['vendor_payment']['amount'],'8.25')
            self.assertEqual(e['vendor_payment']['event_scope']['payer_role'],'BUYER' if route==DIRECT else 'COORDINATOR')
            self.assertEqual(e['vendor_payment']['event_scope']['economic_effect'],{
                DIRECT:'OUTSIDE_OPERATOR_CASH',BORNE:'OPERATOR_EXPENSE',ADVANCE:'OPERATOR_PRINCIPAL_DISBURSEMENT'}[route])
            self.assertEqual('vendor_principal_clearance' in e,route==ADVANCE)
            self.assertEqual(e['cost_per_sale']['amount'],'2')
            if route==ADVANCE:
                r=e['vendor_principal_clearance']
                self.assertEqual(r['amount'],'8.25')
                self.assertEqual(r['event_scope']['economic_effect'],'PRINCIPAL_RECOVERY_NOT_EARNED_REVENUE')
                self.assertEqual(r['event_scope']['due_day'],5)
            self.assertFalse(contract['evidence_verified']);self.assertFalse(contract['execution_authorized'])
            self.assertTrue(contract['evidence_requirements']['delivery_acceptance'])
    def test_existing_line_validator_rejects_amount_role_time_missing_overlap(self):
        c=held(*case());schema,response=claims(c)
        self.assertTrue(validate_cash_allocations(schema,response)['complex_local_claims_complete'])
        for mode in ('amount','role','time','missing','overlap'):
            bad=copy.deepcopy(response);cost=bad['checks']['translation:costs'];rows=cost['cash_allocations']
            vendor=next(r for r in rows if r['event_id']=='vendor_payment')
            principal=next(r for r in rows if r['event_id']=='vendor_principal_clearance')
            if mode=='amount':principal['amount']='20'
            elif mode=='role':principal['event_scope']['economic_effect']='OWN_EARNED_FEE'
            elif mode=='time':principal['event_scope']['due_day']=1
            elif mode=='missing':rows.remove(principal)
            else:principal['receipt']=vendor['receipt'];principal['line_locator']=vendor['line_locator']
            with self.subTest(mode=mode),self.assertRaises(ValueError):validate_cash_allocations(schema,bad)
    def test_unknown_vendor_amount_never_turns_into_zero_proof(self):
        _,q,_=case(DIRECT);terms=dict(q['payer_route_contract'],vendor_amount_per_sale=None)
        r=held(*case(DIRECT,payer_route_contract=terms));c=r['cash_allocation_contract']['complex_local']
        self.assertIn('vendor_payment',c['unresolved_events'])
        self.assertNotIn('vendor_payment',c['events'])
        schema,response=claims(r)
        with self.assertRaises(ValueError):validate_cash_allocations(schema,response)
    def test_current_scope_and_reference_revision_bind_hold_not_proof(self):
        s,q,o=case()
        a=held(s,q,o)
        b=held(s,q,dict(o,target=151))
        self.assertNotEqual(a['fingerprint'],b['fingerprint'])
        c=held(s,dict(q,payer_route_contract=dict(q['payer_route_contract'],reimbursement_lag_days=6)),o)
        self.assertNotEqual(a['fingerprint'],c['fingerprint'])
        q['gb2_binding']['local_term_refs']={'price':[{'source_id':'not-admitted','source_sha256':'f'*64,'scope':{}}]}
        h=held(s,q,o)
        self.assertEqual(h['reference_status'],'INVALID_LOCAL_TERM_REFERENCES')
        self.assertTrue(h['local_reference_errors'])
        self.assertFalse(h['evidence_verified'])
        for x in ({'evidence_ids':[]},{'price':'NaN'}):
            q['gb2_binding']['local_term_refs']=x
            bad=held(s,q,o)
            self.assertEqual(bad['reference_status'],'INVALID_LOCAL_TERM_REFERENCES')
            self.assertFalse(bad['execution_authorized'])
        # NaN is not legal JSON; the exact coordinator input gate must now
        # refuse it before any receipt or plan binding. Valid JSON with an
        # invalid reference still exercises the original per-plan hold above.
        q['gb2_binding']['local_term_refs']={'price':float('nan')}
        with self.assertRaisesRegex(ValueError,'invalid or ambiguous GB1 proposals JSON'):
            held(s,q,o)
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual immutable ledger required')
    def test_actual_unqualified_ledger_keeps_payer_evidence_hold(self):
        _,q,o=case()
        r=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[q],o)
        self.assertEqual(r['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertEqual(r['gb2_integration']['authenticated_qualified_count'],0)
        self.assertIsNone(r['gb2_integration']['selected_plan'])
if __name__=='__main__':unittest.main()
