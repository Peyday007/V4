"""Controlled transport, actual historical negative ledger/aggregate; no approval."""
import base64, copy, os, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import hashlib, json
import qualification
import plan_integration as p
from test_candidate_review_bridge import verified
from test_protected_plan_review_bridge import invoke, identity
from test_plan_review_response import synthetic_pass_shape
from test_acquisition_cohort_bytes import fixture, ACTUAL_AGGREGATE
from test_acquisition_role_clock import controlled, bind_roles
from test_acquisition_event_lineage import ref, encode

def complete_fixture():
    from planning import DELIVERY_SCOPE,CONTACT_COST_SCOPE
    from test_fit_admission_prerequisites import scoped_fit
    from test_fixed_pilot_design import design
    s,proposal,g,_=scoped_fit()
    proposal.update(collection_days=1,delivery_contract={'scope':DELIVERY_SCOPE,'acceptance_lag_days':0,
        'post_acceptance_clearance_days':1,'late_clearance_sensitivity_days':1},
        acquisition_cost_scope=CONTACT_COST_SCOPE,acquisition_cost_per_contact=0,
        pilot_design_contract=design(sample_size=2,contact_schedule=[{'day':0,'contacts':2}],
            observation_cutoff_day=2,review_day=3,max_committed_expense=1240,
            minimum_paid_delivered_cleared=2,conversion_floor='0.2',design_alternative_rate='0.95'))
    packet=qualification.review_packets(s)[0];refs=[packet['fingerprint']+':42']
    with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True):
        t=invoke(s,proposal,g,refs)['proposals'][0]['gb2_binding']['protected_plan_review_request']
    assert t['review_purpose']=='WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY'
    key=next(k for k,v in t['current_request']['review_response_schema']['checks'].items() if v.get('cohort_term_names'))
    return s,proposal,g,refs,t,key

def case(f,raw,second=None,*,all_receipts=False):
    s,proposal,g,refs,t,key=f
    body=synthetic_pass_shape(t['current_request'])
    export_ref=ref('controlled-export',raw)
    addresses=[(export_ref,raw)]+([second] if second else [])
    for r,_ in addresses:
        for k in [key]+['local:'+term for term in t['current_request']['review_response_schema']['checks'][key]['cohort_term_names']]:
            body['checks'][k]['support_evidence'].append(r)
    if all_receipts:
        # Exact bytes for the artificial companion refs are explicitly
        # unrelated to actual transactions. Enough physical lines for
        # allocation locators; not evidence of the amounts asserted.
        replacements={}
        def replace(value):
            if isinstance(value,dict):
                if value.get('kind')=='external_receipt' and value['id'].startswith('fixture-'):
                    ident=value['id']
                    if ident not in replacements:
                        data=('CONTROLLED NONRECEIPT '+ident+'\n').encode()*128
                        rr=ref(ident,data);replacements[ident]=(rr,data)
                    return replacements[ident][0]
                return {k:replace(v) for k,v in value.items()}
            if isinstance(value,list):return [replace(v) for v in value]
            return value
        body=replace(body);addresses+=list(replacements.values())
    response=dict(protocol=t['response_protocol'],protected_request_fingerprint=t['fingerprint'],plan_review_response=body)
    auth=SimpleNamespace(authenticated_response=lambda *a,**k:(response,identity()))
    def run(manifest=None,state=s,*,alternatives=None,goal=g,whole_request=False,whole_ref=None,whole_response=None,whole_task=False,whole_originals=None,whole_reviewer_id=8,work_recovery=None):
        current_auth=auth if whole_response is None else SimpleNamespace(authenticated_response=lambda ident,**k:
            (whole_response,dict(identity(ident),reviewer_id=whole_reviewer_id,created_at='2026-12-25T14:02:00Z')) if ident==44 else (response,identity()))
        with patch.object(qualification,'verify_independent_review',side_effect=verified,create=True),patch.dict(sys.modules,review_authority=current_auth):
            return invoke(state,proposal if alternatives is None else [proposal,*alternatives],goal,refs,[t['fingerprint']+':43'],recovery=manifest,
                          whole_request=whole_request,whole_ref=whole_ref,whole_task=whole_task,whole_originals=whole_originals,work_recovery=work_recovery)
    first=run();r=first['gb2_integration']['plan_review_receipts'][0]
    manifest=dict(protocol='gb1_plan_receipt_recovery_v1',routes=[dict(protected_request_fingerprint=t['fingerprint'],
        review_receipt_fingerprint=p.fingerprint(r),response_fingerprint=r['response_fingerprint'],
        receipts=[dict(id=a['id'],sha256=a['sha256'],data_base64=base64.b64encode(data).decode()) for a,data in addresses])])
    return run,manifest

def projection(out):
    link=out['proposals'][0]['gb2_binding']
    assert out['gb2_integration']['selected_plan'] is None
    route=link['plan_review_resolution']
    assert route['execution_authorized'] is False
    return route['receipt_byte_binding'],link['whole_plan_review_preparation']

class WholePlanRecovery(unittest.TestCase):
    def test_actual_aggregate_bytes_match_but_cannot_support_cohort(self):
        run,m=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
        b,q=projection(run(m))
        self.assertEqual(b['matched_count'],b['required_count'])
        self.assertEqual(b['acquisition_cohort_arithmetic']['status'],'HOLD_NO_MATCHED_TYPED_COHORT')
        self.assertEqual(q['status'],'HOLD_DETERMINISTIC_RECONCILIATION')
        self.assertFalse(q['whole_plan_review_verified'])
        self.assertFalse(q['execution_authorized'])
    def test_role_cash_discrepancy_propagates_from_current_bytes(self):
        f=fixture(True,collection_days=5);doc,raw=controlled(f);r,raw=bind_roles(doc,raw)
        run,m=case(f,encode(doc),(r,raw))
        b,q=projection(run(m))
        self.assertEqual(b['acquisition_cohort_arithmetic']['transaction_role_timing']['cash_reconciliation']['status'],'HOLD_DECLARED_CASH_DISCREPANCY')
        self.assertIn('HOLD_DECLARED_CASH_DISCREPANCY',[x['status'] for x in q['deterministic_holds']])
        self.assertFalse(q['execution_authorized'])
    def test_stale_extra_and_duplicate_routes_are_not_applied(self):
        run,m=case(fixture(True),ACTUAL_AGGREGATE)
        for change in ('target','receipt','response','dup','extra','unknown-doc','duplicate-doc','malformed'):
            q=copy.deepcopy(m);r=q['routes'][0]
            if change=='target':r['protected_request_fingerprint']='a'*64
            elif change=='receipt':r['review_receipt_fingerprint']='a'*64
            elif change=='response':r['response_fingerprint']='a'*64
            elif change=='dup':q['routes'].append(copy.deepcopy(r))
            elif change=='extra':r['approval']=True
            elif change=='unknown-doc':r['receipts'][0]['id']='other'
            elif change=='duplicate-doc':r['receipts'].append(copy.deepcopy(r['receipts'][0]))
            else:r['receipts'][0]['data_base64']='!!!'
            with self.subTest(change=change):
                out=run(q);b,stage=projection(out)
                self.assertEqual(out['gb2_integration']['receipt_recovery_set']['status'],'HOLD_INVALID_RECEIPT_RECOVERY_SET')
                self.assertEqual(b['matched_count'],0)
                self.assertEqual(stage['status'],'HOLD_RECEIPT_RECOVERY_SET')
    def test_missing_and_tampered_bytes_hold(self):
        run,m=case(complete_fixture(),ACTUAL_AGGREGATE,all_receipts=True)
        q=copy.deepcopy(m);q['routes'][0]['receipts']=[]
        b,stage=projection(run(q));self.assertEqual(b['missing_count'],b['required_count']);self.assertEqual(stage['status'],'HOLD_RECEIPT_BYTES')
        q=copy.deepcopy(m);q['routes'][0]['receipts'][0]['data_base64']=base64.b64encode(b'wrong').decode()
        b,stage=projection(run(q));self.assertEqual(b['invalid_count'],1);self.assertEqual(stage['status'],'HOLD_RECEIPT_BYTES')
    def test_translation_cannot_be_whole_plan(self):
        run,m=case(fixture(False),ACTUAL_AGGREGATE)
        b,stage=projection(run(m));self.assertEqual(b['matched_count'],1)
        self.assertEqual(stage['status'],'HOLD_NOT_WHOLE_PLAN_REVIEW')
    def test_real_unqualified_ledger_cannot_receive_controlled_route(self):
        path=os.environ.get('GOAL2_REAL_LEDGER')
        if not path:self.skipTest('requires real ledger')
        run,m=case(fixture(True),ACTUAL_AGGREGATE)
        out=run(m,Path(path));g=out['gb2_integration']
        self.assertEqual(g['authenticated_qualified_count'],0)
        self.assertEqual(g['receipt_recovery_set']['status'],'HOLD_INVALID_RECEIPT_RECOVERY_SET')
        self.assertIsNone(g['selected_plan'])
        self.assertNotIn('whole_plan_review_preparation',out['proposals'][0]['gb2_binding'])
    def test_invalid_member_blocks_other_current_route_in_same_set(self):
        from test_plan_receipt_recovery import recovered_case
        routes={};entries=[]
        for translation in (False,True):
            t,r,route,doc=recovered_case(translation)
            routes[t['fingerprint']]=(t,r,route)
            entries.append(dict(protected_request_fingerprint=t['fingerprint'],review_receipt_fingerprint=p.fingerprint(r),
                response_fingerprint=r['response_fingerprint'],receipts=[dict(id=doc['id'],sha256=doc['sha256'],
                data_base64=base64.b64encode(doc['data']).decode())]))
        m=dict(protocol=p.RECOVERY_PROTOCOL,routes=entries)
        status,bindings=p.apply_current_receipt_recovery(routes,m)
        self.assertEqual(len(bindings),2);self.assertEqual(status['status'],'CURRENT_RECOVERY_ADDRESSES_BOUND_ONLY')
        entries[1]['response_fingerprint']='b'*64
        status,bindings=p.apply_current_receipt_recovery(routes,m)
        self.assertEqual(status['status'],'HOLD_INVALID_RECEIPT_RECOVERY_SET');self.assertEqual(bindings,{})
    def test_duplicate_json_and_null_fail_closed(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            path=Path(d)/'recovery.json'
            for raw in ('null','{"protocol":"a","protocol":"b","routes":[]}', '[]','bad'):
                path.write_text(raw);self.assertEqual(p.read_recovery_manifest(path),{})
            self.assertEqual(p.read_recovery_manifest(path.with_name('absent')), {})
