"""Controlled source-startup allocation claims; no receipt bytes or commercial proof."""
import copy
import unittest
import investigation
import qualification
import plan_integration as p
from test_investigation import finding
from test_startup_source_binding import startup_case
from test_plan_integration import invoke
from test_plan_review_response import shaped,synthetic_pass_shape,fake_receipt

def case():
    s,q,g,_=startup_case();d=s['investigations']['dossiers']['freight'][-1]
    d['findings'].append(finding('insurance','The initial insurance premium is $50.',50,50))
    d['model']['startup']=[{'what':'Business license','low':50,'high':50,'finding_ids':['license']},
                         {'what':'General liability insurance (annual)','low':50,'high':50,'finding_ids':['insurance']}]
    d['challenge_fingerprint']=investigation.decision_fingerprint(d['model'],d['findings'],d['frame'],None)
    q['gb2_binding']['packet_fingerprint']=qualification.review_packets(s)[0]['fingerprint']
    return invoke(s,[q],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']

def claim(req, amounts=(None,None), spans=('lines:1-1','lines:2-2')):
    response=shaped(req); receipt=fake_receipt('single-setup-document')
    response['checks']['local:setup_cost'].update(status='SUPPORTED',reason='Controlled asserted local expense.',
        support_evidence=[receipt],decisive_next_check=None)
    event=req['review_response_schema']['cash_allocation_contract']['complex_local']['events']['setup_cost']
    for i,ident in enumerate(('license','insurance')):
        src={'kind':'packet_finding','id':ident,'sha256':req['review_response_schema']['context_references']['packet_finding:'+ident]['sha256']}
        row=response['checks']['startup:'+str(i)]
        row.update(status='SUPPORTED',reason='Controlled partially reconciled expense claim.',support_evidence=[src,receipt],
                   mapped_local_terms=['setup_cost'],decisive_next_check=None)
        if amounts[i] is not None:
            row['cash_allocations']=[dict(event_id='setup_cost',amount=amounts[i],receipt=receipt,
                line_locator=spans[i],event_scope=copy.deepcopy(event['event_scope']))]
    return response

class StartupAllocation(unittest.TestCase):
    def test_receipt_id_alone_cannot_cover_two_startup_costs(self):
        req=case()
        self.assertFalse(p.validate_plan_review_response(req,claim(req))['valid_response'])

    def test_partial_exact_disjoint_amounts_allowed_without_verifying_evidence(self):
        req=case();good=claim(req,('25','25'))
        r=p.validate_plan_review_response(req,good)
        self.assertTrue(r['valid_response'])
        self.assertFalse(r['evidence_verified']);self.assertFalse(r['execution_authorized'])
        partial=copy.deepcopy(good)
        partial['checks']['startup:1']=shaped(req)['checks']['startup:1']
        self.assertTrue(p.validate_plan_review_response(req,partial)['valid_response'])

    def test_different_lines_cannot_overallocate_and_same_line_cannot_double_allocate(self):
        req=case()
        for bad in (claim(req,('50','50')),claim(req,('25','25'),('lines:1-2','lines:2-3'))):
            self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
        bad=claim(req,('25','25'))
        allocation=bad['checks']['startup:1']['cash_allocations'][0]
        alias=dict(allocation['receipt'],id='alternate-address')
        allocation.update(receipt=alias,line_locator='lines:1-1')
        bad['checks']['startup:1']['support_evidence'].append(alias)
        bad['checks']['local:setup_cost']['support_evidence'].append(alias)
        self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])

    def test_full_local_costs_must_include_exact_partial_claims_not_double_count_them(self):
        req=case();r=claim(req,('25','25'))
        complete=synthetic_pass_shape(req)
        r['checks']['translation:costs']=complete['checks']['translation:costs']
        r['checks']['translation:costs']['cash_allocations']=[
            x for x in r['checks']['translation:costs']['cash_allocations'] if x['event_id']!='setup_cost']
        own=[]
        for i in range(2):own.extend(copy.deepcopy(r['checks']['startup:'+str(i)]['cash_allocations']))
        # Preserve other local event checks and ensure receipt span numbers
        # are disjoint (their fixture receipts have distinct content digests).
        for ev in r['checks']['translation:costs']['cash_allocations']:
            term=req['review_response_schema']['cash_allocation_contract']['complex_local']['events'][ev['event_id']]['local_term']
            r['checks']['local:'+term]=complete['checks']['local:'+term]
        r['checks']['translation:costs']['support_evidence'].append(own[0]['receipt'])
        r['checks']['translation:costs']['cash_allocations'].extend(own)
        self.assertTrue(p.validate_plan_review_response(req,r)['valid_response'])
        bad=copy.deepcopy(r)
        rows=bad['checks']['translation:costs']['cash_allocations']
        next(x for x in rows if x['event_id']=='setup_cost')['line_locator']='lines:5-5'
        self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])

    def test_wrong_event_scope_missing_mapping_and_zero_padding_rejected(self):
        req=case()
        for badtype in ('scope','event','missing','zero'):
            bad=claim(req,('25','25'));a=bad['checks']['startup:0']['cash_allocations'][0]
            if badtype=='scope':a['event_scope']['due_day']=3
            elif badtype=='event':a['event_id']='price'
            elif badtype=='missing':bad['checks']['startup:0']['cash_allocations']=[]
            else:a['amount']='0'
            self.assertFalse(p.validate_plan_review_response(req,bad)['valid_response'])
