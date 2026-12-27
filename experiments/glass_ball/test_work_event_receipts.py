"""Controlled event receipts on historical diagnostic economics; no actual payment proof."""
import copy
import hashlib
import json
import os
from datetime import date, timedelta
from pathlib import Path
import unittest

import test_dated_work_exposure as d
from test_work_evidence_contract import case, held, CID
from test_plan_integration import invoke
from test_objective_funding import MARKET
from test_work_deadline_proof import goal, ordered
from brain_handoff import prepare

def scoped_case():
    s,packet,p,g=case()
    p['local_scope']=dict(MARKET);g['objective_scope']=dict(MARKET,evidence_not_before='2026-12-01')
    return s,packet,p,g

def get(s,p,g):
    return held(s,p,g)['work_event_receipt_contract']

def rows_for(manifest,*,digest=None):
    start=date(2026,12,1);rows=[]
    for i,r in enumerate(manifest['requirements'],1):
        scope=copy.deepcopy(r['event_scope'])
        due=scope['closure_not_before_day']
        rows.append({'requirement_id':r['id'],'event_scope':scope,
            'event_date':(start+timedelta(days=scope['day'])).isoformat(),
            'closure_not_before_date':None if due is None else (start+timedelta(days=due)).isoformat(),
            'occurrence_id':f'controlled-occurrence-{i}',
            'receipt':{'kind':'external_receipt','id':'controlled-document','sha256':digest or 'a'*64},
            'line_locator':f'lines:{i}-{i}','amount':r['amount'],'owner_minutes':r['owner_minutes']})
    return {'contract_fingerprint':manifest['fingerprint'],'origin_date':start.isoformat(),'rows':rows}

def submitted(s,p,g,submission):
    q=copy.deepcopy(p);q['gb2_binding']['work_event_receipt_claims']=submission
    c=held(s,q,g)
    assert not c['evidence_verified'] and not c['independent_lineage_verified'] and not c['execution_authorized']
    return c['work_event_receipt_claim_audit']

class WorkEventReceipts(unittest.TestCase):
    def test_typed_roles_capture_fee_clearance_and_closure(self):
        s,_,p,g=scoped_case();m=get(s,p,g)
        req={r['id']:r for r in m['requirements']}
        for role,seq,amount in [('INTAKE_TERMS',2,None),('WORK_EXPENSE',3,'110'),('ACCEPTANCE',6,None),
            ('CAPTURE_GROSS',7,'1250'),('PROCESSOR_FEE',7,'5'),('BANK_NET_PAYOUT',10,'1245'),('OBLIGATION_CLOSURE',12,None)]:
            r=req[f'event:{seq}:{role}'];self.assertEqual(r['amount'],amount)
            self.assertEqual(r['event_scope']['payer_id'],'buyer-a')
            self.assertEqual(r['event_scope']['closure_not_before_day'],37)
        self.assertIn('event:12:OWNER_MINUTES',req)
        self.assertIn('timeline:ORIGIN',req)
        self.assertEqual(m['status'],'DECLARED_EVENT_REQUIREMENTS_ONLY')
        self.assertFalse(m['actual_observations'])
        self.assertEqual(m['objective_proposal_fingerprint'],held(s,p,g)['objective_proposal_fingerprint'])
        a=submitted(s,p,g,rows_for(m))
        self.assertEqual(a['status'],'CLAIM_RECONCILIATION_ONLY')
        self.assertFalse(a['receipt_lines_verified'])
        self.assertEqual(a['unresolved_requirements'],[])
        self.assertEqual(a['reconciled_requirement_count'],len(req))

    def test_partial_missing_unpaid_intakes_and_zero_claims(self):
        s,_,p,g=scoped_case()
        p['dated_work_contract']['events']=d.ordered([(0,d.action('FIXED_SPEND',amount=57)),
            (1,d.intake('a','buyer-a')),(2,d.action('WORK_SPEND',order_id='a',amount=110)),(37,d.action('CLOSE',order_id='a'))])
        m=get(s,p,g);r=rows_for(m)
        self.assertTrue(any(x['id']=='event:2:INTAKE_TERMS' for x in m['requirements']))
        self.assertFalse(any(x['role']=='CAPTURE_GROSS' for x in m['requirements']))
        r['rows']=[x for x in r['rows'] if x['requirement_id']!='event:2:INTAKE_TERMS']
        a=submitted(s,p,g,r)
        self.assertEqual(a['status'],'INCOMPLETE_CLAIM_SET')
        self.assertIn('event:2:INTAKE_TERMS',a['unresolved_requirements'])
        r=rows_for(m);a=submitted(s,p,g,r)
        self.assertEqual(a['status'],'CLAIM_RECONCILIATION_ONLY')
        self.assertFalse(a['receipt_lines_verified'])
        # A complete declared unpaid path is not paid demand or cohort completeness.
        self.assertFalse(a['actual_observations'])

    def test_conflict_stale_cross_order_alias_amount_and_chronology(self):
        s,_,p,g=scoped_case();m=get(s,p,g);good=rows_for(m)
        for mutation in ('stale','wrong_payer','wrong_order','wrong_currency','wrong_day','bad_calendar','wrong_due',
                         'wrong_amount','wrong_minutes','duplicate_occurrence','duplicate_line_alias','conflicting_digest',
                         'unknown_role','noncanonical_locator','gateway_as_receipt','zero_padding'):
            b=copy.deepcopy(good);r=b['rows'];gross=next(x for x in r if x['requirement_id']=='event:7:CAPTURE_GROSS')
            fee=next(x for x in r if x['requirement_id']=='event:7:PROCESSOR_FEE')
            if mutation=='stale':b['contract_fingerprint']='0'*64
            elif mutation=='wrong_payer':gross['event_scope']['payer_id']='buyer-b'
            elif mutation=='wrong_order':gross['event_scope']['order_id']='b'
            elif mutation=='wrong_currency':gross['event_scope']['local_scope']['currency']='EUR'
            elif mutation=='wrong_day':gross['event_date']='2026-12-12'
            elif mutation=='bad_calendar':b['origin_date']='2026-02-30'
            elif mutation=='wrong_due':gross['closure_not_before_date']='2027-01-06'
            elif mutation=='wrong_amount':gross['amount']='1251'
            elif mutation=='wrong_minutes':gross['owner_minutes']=1
            elif mutation=='duplicate_occurrence':fee['occurrence_id']=gross['occurrence_id'].upper()
            elif mutation=='duplicate_line_alias':fee['receipt']['id']='alias';fee['line_locator']=gross['line_locator']
            elif mutation=='conflicting_digest':fee['receipt']['sha256']='b'*64
            elif mutation=='unknown_role':gross['requirement_id']='event:7:ACTUAL_PROFIT'
            elif mutation=='noncanonical_locator':gross['line_locator']='line 7'
            elif mutation=='gateway_as_receipt':
                gross['receipt']['id']='retained-excerpt-alias'
                gross['receipt']['sha256']=next(iter(held(s,p,g)['retained_source_context'].values()))['admission_manifest']['sha256']
            elif mutation=='zero_padding':fee['amount']='0'
            with self.subTest(mutation=mutation):
                self.assertEqual(submitted(s,p,g,b)['status'],'INVALID_EVENT_RECEIPT_CLAIMS')

    def test_split_expense_shortfall_and_zero_singleton(self):
        s,_,p,g=scoped_case();m=get(s,p,g);b=rows_for(m)
        expense=next(x for x in b['rows'] if x['requirement_id']=='event:3:WORK_EXPENSE')
        expense['amount']='15';extra=copy.deepcopy(expense);extra.update(amount='95',line_locator='lines:200-200',occurrence_id='second-expense')
        b['rows'].append(extra)
        self.assertEqual(submitted(s,p,g,b)['status'],'CLAIM_RECONCILIATION_ONLY')
        extra['amount']='94'
        a=submitted(s,p,g,b);self.assertEqual(a['status'],'INCOMPLETE_CLAIM_SET');self.assertIn('event:3:WORK_EXPENSE',a['unresolved_requirements'])
        zero=next(x for x in b['rows'] if x['requirement_id']=='event:3:OWNER_MINUTES')
        b['rows'].append(dict(zero,line_locator='lines:201-201',occurrence_id='second-zero'))
        self.assertEqual(submitted(s,p,g,b)['status'],'INVALID_EVENT_RECEIPT_CLAIMS')

    def test_refund_before_after_payout_and_open_unbounded(self):
        s,_,p,g=scoped_case()
        base=[(0,d.action('FIXED_SPEND',amount=57)),(1,d.intake('a','buyer-a')),(2,d.action('WORK_SPEND',order_id='a',amount=110)),
              (3,d.action('ACCEPT',order_id='a')),(3,d.action('CAPTURE',order_id='a',amount=1250,fee=5))]
        for cleared,v in [(False,'5'),(True,'1250')]:
            p['dated_work_contract']['events']=d.ordered(base+([(4,d.action('PAYOUT',order_id='a',amount=1245))] if cleared else [])+
                   [(5,d.action('REFUND',order_id='a',amount=1250))])
            m=get(s,p,g);req={x['role']:x for x in m['requirements']}
            self.assertEqual(req['REFUND_GROSS']['amount'],'1250')
            self.assertEqual(req['REFUND_BANK_DEBIT']['amount'],v)
            self.assertNotIn('OBLIGATION_CLOSURE',req)
            self.assertEqual(m['open_intakes_at_final'],['a'])
            self.assertEqual(submitted(s,p,g,rows_for(m))['status'],'CLAIM_RECONCILIATION_ONLY')
        p['preproof_work_contract']=dict(d.TERMS,revision_scope='UNLIMITED',revision_round_limit=None)
        m=get(s,p,g);self.assertEqual(m['status'],'NO_AUDITED_EVENT_BASIS')
        self.assertEqual(m['requirements'],[])
        self.assertEqual(submitted(s,p,g,rows_for(m))['status'],'EVENT_BASIS_UNRESOLVED')

    def test_no_run_unscoped_and_revision_without_fabricated_events(self):
        s,_,p,g=scoped_case();m=get(s,p,g);b=rows_for(m)
        p['dated_work_contract']['events'][2]['owner_minutes']=1
        g['owner_time_budget']['total_remaining_minutes']=1;g['owner_time_budget']['available_minutes_by_day']=[1]*31
        self.assertEqual(submitted(s,p,g,b)['status'],'INVALID_EVENT_RECEIPT_CLAIMS')
        p['dated_work_contract']['events']=[]
        m=get(s,p,g);self.assertEqual(m['status'],'NO_DECLARED_EVENTS')
        self.assertEqual(submitted(s,p,g,rows_for(m))['status'],'EVENT_BASIS_UNRESOLVED')
        s,_,p,g=case();m=get(s,p,g)
        self.assertEqual(m['status'],'UNSCOPED_EVENT_REQUIREMENTS_ONLY')
        self.assertEqual(submitted(s,p,g,rows_for(m))['status'],'EVENT_SCOPE_UNRESOLVED')

    def test_standing_obligation_and_exact_numeric_declaration(self):
        from test_standing_cash import schedule
        s,_,p,g=scoped_case()
        p['standing_cost_contract']=schedule(('standing-a',0,100),('standing-b',29,200))
        p['dated_work_contract']['events'][1]['day']='1.0'
        g.update(preproof_cap=600,starting_cash=600)
        m=get(s,p,g);req={r['id']:r for r in m['requirements']}
        self.assertEqual(req['standing:standing-b:STANDING_PAYMENT']['amount'],'200')
        self.assertEqual(req['standing:standing-b:STANDING_PAYMENT']['event_scope']['day'],29)
        self.assertEqual(req['event:2:INTAKE_TERMS']['event_scope']['day'],1)
        b=rows_for(m)
        self.assertEqual(submitted(s,p,g,b)['status'],'CLAIM_RECONCILIATION_ONLY')
        b['rows']=[r for r in b['rows'] if r['requirement_id']!='standing:standing-b:STANDING_PAYMENT']
        self.assertIn('standing:standing-b:STANDING_PAYMENT',submitted(s,p,g,b)['unresolved_requirements'])

    def test_receipt_claims_cannot_be_smuggled_into_other_plan_route(self):
        import test_local_term_refs as local
        s,_,p,g=local.LocalTermRefs().case()
        p['gb2_binding']['work_event_receipt_claims']={}
        r=invoke(s,[p],g)
        self.assertEqual(r['proposals'][0]['gb2_binding']['status'],'INVALID_WORK_EVENT_RECEIPT_BINDING')
        self.assertFalse(r['execution_authorized'])

    def test_bad_claims_and_revised_scope_have_distinct_addresses(self):
        s,_,p,g=scoped_case();m=get(s,p,g);b=rows_for(m)
        a=copy.deepcopy(b);a['rows'][0]['occurrence_id']=''
        z=copy.deepcopy(b);z['rows'][0]['event_date']='2026-12-03'
        x,y=submitted(s,p,g,a),submitted(s,p,g,z)
        self.assertEqual(x['status'],'INVALID_EVENT_RECEIPT_CLAIMS')
        self.assertEqual(y['status'],'INVALID_EVENT_RECEIPT_CLAIMS')
        self.assertNotEqual(x['submitted_claims_sha256'],y['submitted_claims_sha256'])
        self.assertNotEqual(x['reason'],y['reason'])

    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'actual retained ledger required')
    def test_real_gateway_never_receipt_and_current_ledger_not_qualified(self):
        original=json.loads(Path(os.environ['GOAL2_REAL_LEDGER']).read_text())
        s,_,p,g=scoped_case()
        claim=original['claims'][CID];s['claims']={CID:claim};s['cycles']=[next(x for x in original['cycles'] if x.get('id')==claim['cycle'])]
        _,a=prepare(s,CID);p['gb2_binding']['local_term_refs']['preproof_work_contract.draft_cost_per_attempt'][0]['source_sha256']=a['sha256']
        m=get(s,p,g)
        b=rows_for(m,digest=a['sha256'])
        self.assertEqual(submitted(s,p,g,b)['status'],'INVALID_EVENT_RECEIPT_CLAIMS')
        p['gb2_binding']['work_event_receipt_claims']=b
        res=invoke(original,[p],g)
        self.assertEqual(res['proposals'][0]['gb2_binding']['status'],'PACKET_NOT_CURRENT')
        self.assertEqual(res['gb2_integration']['authenticated_qualified_count'],0)
        self.assertFalse(res['execution_authorized'])

if __name__=='__main__':unittest.main()
