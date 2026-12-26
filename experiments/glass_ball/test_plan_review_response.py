"""Review response shape and current scope only. No authenticated commercial receipt."""
import copy, hashlib, os
from decimal import Decimal
from pathlib import Path
import unittest
import plan_integration as integration
import test_objective_fit_packet
from test_plan_integration import invoke

def fit_case():
    s,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
    return s,p,g,invoke(s,[p],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']

def translation_case():
    s,_,p,g=test_objective_fit_packet.ObjectiveFitPacket().feasible()
    p.update(acquisition_cost_per_contact=1,
             acquisition_cost_scope='PER_DISTINCT_ELIGIBLE_CONTACT_EXCLUDED_FROM_OTHER_COSTS')
    return invoke(s,[p],g)['proposals'][0]['gb2_binding']['source_to_local_translation_request']

def fake_receipt(name):
    # Syntactic only. Explicitly no real receipt bytes or verified authority.
    return {'kind':'external_receipt','id':'fixture-'+name,'sha256':hashlib.sha256(name.encode()).hexdigest()}

def shaped(req,decision='NEEDS_EVIDENCE'):
    schema=req['review_response_schema']
    checks={}
    for key,c in schema['checks'].items():
        checks[key]={'status':'UNRESOLVED','reason':'Actual source and local receipt not verified.',
                     'support_evidence':[],'counterevidence':[],'counterevidence_resolution':None,
                     'mapped_local_terms':[],'cash_allocations':[],'decisive_next_check':'Read the current matched external receipt.'}
    return {'protocol':schema['response_protocol'],'request_fingerprint':req['fingerprint'],
            'candidate_packet_fingerprint':req['candidate_packet_fingerprint'],
            'ledger_sha256':req['ledger_sha256'],'objective_proposal_fingerprint':req['objective_proposal_fingerprint'],
            'decision':decision,'checks':checks,'cheapest_real_world_test':'Validate matched actual paid and fulfilled cohort.'}

def synthetic_pass_shape(req):
    response=shaped(req,'PASS')
    schema=req['review_response_schema']
    for key,row in response['checks'].items():
        descriptor=schema['checks'][key]
        row.update(status='NOT_APPLICABLE' if descriptor['item_kind']=='local_term' and descriptor['allow_not_applicable'] else 'SUPPORTED',
                   reason='Controlled shape asserts receipt coverage only.',
                   decisive_next_check=None,support_evidence=[fake_receipt(key)])
        if descriptor['item_kind']=='source_term' or descriptor.get('coherence_check'):
            ids=descriptor['candidate_finding_ids']
            for ident in (ids if descriptor.get('require_all_candidate_findings_addressed') else ids[:1]):
                r=schema['context_references']['packet_finding:'+ident]
                row['support_evidence'].append({'kind':'packet_finding','id':ident,'sha256':r['sha256']})
        if descriptor['item_kind']=='source_term':
            row['mapped_local_terms']=['price' if descriptor['term']=='price' or descriptor.get('allowed_local_terms')==['price'] else 'cost_per_sale']
    # Synthetic joint-cohort proof explicitly cites each local claim.
    for key,descriptor in schema['checks'].items():
        if descriptor.get('cohort_term_names'):
            for term in descriptor['cohort_term_names']:
                for ref in response['checks']['local:'+term]['support_evidence']:
                    if ref not in response['checks'][key]['support_evidence']:
                        response['checks'][key]['support_evidence'].append(ref)
    # Explicit artificial monetary allocations only, never receipt proofs.
    contracts=schema['cash_allocation_contract']
    scalar=contracts.get('scalar_source')
    if scalar and all('source:'+k in schema['checks'] for k in scalar['source_amounts']):
        local={k:Decimal(v) for k,v in scalar['local_unit_amounts'].items()}
        cost_keys=[key for key in scalar['source_amounts'] if schema['checks']['source:'+key]['allowed_local_terms']!=['price']]
        # Fixture charges fee against its payment cost first; other positive
        # source components can split across cost and fee as required.
        cost_keys.sort(key=lambda k:(k!='payment',k))
        for key in [k for k in scalar['source_amounts'] if k not in cost_keys]+cost_keys:
            row=response['checks']['source:'+key]
            total=Decimal(scalar['source_amounts'][key])
            allowed=schema['checks']['source:'+key]['allowed_local_terms']
            remaining=total
            for dest in ['fee_rate','cost_per_sale'] if 'fee_rate' in allowed else allowed:
                amt=min(remaining,local[dest])
                if amt>0 or total==0 and dest==allowed[0]:
                    row['cash_allocations'].append(dict(local_term=dest,amount=format(amt,'f'),
                        receipt=row['support_evidence'][0],line_locator='fixture-line-'+key+'-'+dest,
                        scope=copy.deepcopy(scalar['scope'])))
                    remaining-=amt;local[dest]-=amt
            assert remaining==0
            row['mapped_local_terms']=[r['local_term'] for r in row['cash_allocations']]
    funding=contracts.get('opening_funding')
    if funding:
        row=response['checks'][funding['check_id']]
        for term,raw in funding['amounts'].items():
            if Decimal(raw)>0:
                row['cash_allocations'].append(dict(funding_term=term,amount=format(Decimal(raw),'f'),
                    posting_id='fixture-posting-'+term,receipt=row['support_evidence'][0],
                    line_locator='fixture-line-'+term,effective_date=funding['scope']['as_of'],
                    scope=copy.deepcopy(funding['scope'])))
        row['cash_allocations'].sort(key=lambda r:(r['effective_date'],r['posting_id']))
    complex_local=contracts.get('complex_local')
    if complex_local:
        check=response['checks'][complex_local['check_id']]
        for ident,event in complex_local['events'].items():
            local=response['checks'].get('local:'+event['local_term'])
            if local is None:continue # Deliberately malformed-request probes must reach validation.
            ref=local['support_evidence'][0]
            if ref not in check['support_evidence']:check['support_evidence'].append(ref)
            check['cash_allocations'].append(dict(event_id=ident,amount=event['amount'],receipt=ref,
                line_locator='fixture-event-'+ident,event_scope=copy.deepcopy(event['event_scope'])))
    # One canonical, disjoint line per artificial claim. Actual line bytes
    # do not exist for these synthetic receipts.
    for n,row in enumerate((r for c in response['checks'].values() for r in c['cash_allocations']),1):
        row['line_locator']=f'lines:{n}-{n}'
    return response

class PlanReviewResponse(unittest.TestCase):
    def test_exact_fit_requires_all_term_and_proof_checks_but_unauthenticated_shape_never_approves(self):
        _,_,_,req=fit_case()
        schema=req['review_response_schema']
        self.assertEqual(set(schema['checks']),{'local:'+k for k in req['review_dossier']['local_term_evidence']}|{'proof:'+k for k in req['required_proofs']}|{'source:'+k for k in req['review_dossier']['source_term_manifest']['terms']})
        unresolved=integration.validate_plan_review_response(req,shaped(req))
        self.assertTrue(unresolved['valid_response'])
        self.assertEqual(unresolved['claimed_decision'],'NEEDS_EVIDENCE')
        self.assertFalse(unresolved['independently_verified'])
        response=synthetic_pass_shape(req)
        out=integration.validate_plan_review_response(req,response)
        self.assertTrue(out['valid_response'])
        self.assertEqual(out['claimed_decision'],'PASS')
        self.assertEqual(out['admission_status'],'UNVERIFIED_RESPONSE_SHAPE_ONLY')
        self.assertNotIn('decision',out)
        self.assertTrue(out['unresolved_external_receipts'])
        self.assertEqual(out['response_fingerprint'],integration.fingerprint(response))
        for k in ('independently_verified','evidence_verified','objective_fit_verified','translation_verified','execution_authorized'):
            self.assertFalse(out[k])
    def test_whole_plan_exact_request_revision_and_tampering_are_refused(self):
        s,p,g,req=fit_case()
        response=shaped(req)
        changed=invoke(s,[p],dict(g,deadline_days=g['deadline_days']+1))['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertFalse(integration.validate_plan_review_response(changed,response)['valid_response'])
        changed=invoke(s,[dict(p,setup_cost=1)],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertFalse(integration.validate_plan_review_response(changed,response)['valid_response'])
        revised=copy.deepcopy(s);revised['cycles'].append({'id':'fixture-other-cycle'})
        changed=invoke(revised,[p],g)['proposals'][0]['gb2_binding']['objective_fit_review_request']
        self.assertFalse(integration.validate_plan_review_response(changed,response)['valid_response'])
        bad=copy.deepcopy(req);bad['objective']['target']+=1
        self.assertFalse(integration.validate_plan_review_response(bad,response)['valid_response'])
        for field in ('candidate_packet_fingerprint','ledger_sha256','objective_proposal_fingerprint'):
            bad=copy.deepcopy(response);bad[field]='a'*64
            self.assertFalse(integration.validate_plan_review_response(req,bad)['valid_response'])
    def test_reference_manifest_rejects_unknown_wrong_digest_or_context_only_local_proof(self):
        _,_,_,req=fit_case()
        schema=req['review_response_schema']; ref=schema['context_references']['packet_finding:price']
        for item in ({'kind':'packet_finding','id':'fake','sha256':ref['sha256']},
                     {'kind':'packet_finding','id':'price','sha256':'a'*64},
                     {'kind':'packet_finding','id':'price','sha256':ref['sha256']}):
            response=synthetic_pass_shape(req)
            response['checks']['local:price']['support_evidence']=[item]
            self.assertFalse(integration.validate_plan_review_response(req,response)['valid_response'])
    def test_missing_check_fake_authority_counterevidence_and_status_mismatch_fail_closed(self):
        _,_,_,req=fit_case()
        good=synthetic_pass_shape(req)
        bad=[]
        p=copy.deepcopy(good);p['checks'].pop('proof:cash_sequence');bad.append(p)
        p=copy.deepcopy(good);p['independently_verified']=True;bad.append(p)
        p=copy.deepcopy(good);p['checks']['local:price']['status']='NOT_APPLICABLE';bad.append(p)
        p=copy.deepcopy(good);p['checks']['local:price']['counterevidence']=[fake_receipt('opposite')];bad.append(p)
        p=shaped(req,'PASS');bad.append(p)
        p=copy.deepcopy(good);p['checks']['local:price']['support_evidence'].append(p['checks']['local:price']['support_evidence'][0]);bad.append(p)
        for response in bad:
            self.assertFalse(integration.validate_plan_review_response(req,response)['valid_response'])
        no=shaped(req,'REJECT')
        self.assertFalse(integration.validate_plan_review_response(req,no)['valid_response'])
        no['checks']['proof:cash_sequence'].update(status='CONTRADICTED',counterevidence=[fake_receipt('counter')])
        self.assertTrue(integration.validate_plan_review_response(req,no)['valid_response'])
        self.assertFalse(integration.validate_plan_review_response(req,no)['execution_authorized'])
    def test_external_receipt_digest_conflict_and_address_claims_remain_unverified(self):
        _,_,_,req=fit_case()
        response=synthetic_pass_shape(req)
        source=response['checks']['local:price']['support_evidence'][0]
        response['checks']['local:cost_per_sale']['support_evidence']=[dict(source,sha256='b'*64)]
        self.assertFalse(integration.validate_plan_review_response(req,response)['valid_response'])
        response=synthetic_pass_shape(req)
        disputed=response['checks']['local:price']
        disputed['counterevidence']=[fake_receipt('opposite')]
        disputed['counterevidence_resolution']='Controlled response claims a scope distinction.'
        out=integration.validate_plan_review_response(req,response)
        self.assertTrue(out['valid_response'])
        self.assertFalse(out['evidence_verified'])
        self.assertIn('fixture-opposite',{r['id'] for r in out['unresolved_external_receipts']})
        # Even a complete review-shaped result with apparently concrete
        # external IDs/addresses cannot establish receipt bytes or lineage.
        self.assertFalse(out['independently_verified'])
        self.assertFalse(out['objective_fit_verified'])
    def test_translation_requires_source_mapping_and_exact_source_refs_but_no_fit_approval(self):
        req=translation_case(); good=synthetic_pass_shape(req)
        schema=req['review_response_schema']
        self.assertEqual(set(k for k in schema['checks'] if k.startswith('source:')),{'source:'+k for k in req['source_terms']})
        out=integration.validate_plan_review_response(req,good)
        self.assertTrue(out['valid_response']);self.assertFalse(out['translation_verified'])
        self.assertFalse(out['objective_fit_verified'])
        for mapping in ([],['not_modelled']):
            bad=copy.deepcopy(good);bad['checks']['source:price']['mapped_local_terms']=mapping
            self.assertFalse(integration.validate_plan_review_response(req,bad)['valid_response'])
        bad=copy.deepcopy(good);bad['checks']['source:price']['support_evidence']=[fake_receipt('wrong')]
        self.assertFalse(integration.validate_plan_review_response(req,bad)['valid_response'])
        bad=copy.deepcopy(good);bad['checks']['source:price']['mapped_local_terms']=['standing_cost_contract']
        self.assertFalse(integration.validate_plan_review_response(req,bad)['valid_response'])
    def test_proposal_injection_not_a_review_intake(self):
        s,p,g,req=fit_case()
        p['gb2_binding']['fit_review_response']=synthetic_pass_shape(req)
        result=invoke(s,[p],g)
        self.assertEqual(result['proposals'][0]['gb2_binding']['status'],'INVALID_BINDING')
        self.assertIsNone(result['gb2_integration']['selected_plan'])
        self.assertFalse(result['execution_authorized'])
    @unittest.skipUnless(os.environ.get('GOAL2_REAL_LEDGER'),'Exact immutable ledger required')
    def test_real_unqualified_ledger_has_no_review_request_to_validate(self):
        _,p,g,req=fit_case()
        result=invoke(Path(os.environ['GOAL2_REAL_LEDGER']),[p],g)
        self.assertNotIn('objective_fit_review_request',result['proposals'][0]['gb2_binding'])
        self.assertNotIn('source_to_local_translation_request',result['proposals'][0]['gb2_binding'])
        self.assertFalse(integration.validate_plan_review_response(None,shaped(req))['valid_response'])
        self.assertEqual(result['gb2_integration']['authenticated_qualified_count'],0)
