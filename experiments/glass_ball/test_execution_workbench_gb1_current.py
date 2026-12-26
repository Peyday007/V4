"""Historical v15 G2-generated controlled interfaces; no actual source or reviewer proof."""
import copy,gzip,hashlib,json,unittest
from pathlib import Path
from execution_workbench_gb1 import prepare,prepare_checks,_gb1_digest
from execution_workbench_gb1_resolution import prepare_resolution
from test_execution_workbench_gb1_resolution import bundle as historical

def raw(value):return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
def digest(value):return hashlib.sha256(raw(value)).hexdigest()
def cases():return json.loads(gzip.decompress(Path(__file__).with_name('goal5_g2_v15_v12_resolution_fixture_20261225.json.gz').read_bytes()))['cases']
def prepare_req(req,origin='FIXTURE'):
    return prepare(raw(req),digest(req),origin=origin,as_of='2026-12-25T23:00:00Z',focus={})
def resolve(case,ids,origin='FIXTURE'):
    w,r=case['protected_request'],case['resolution']
    return prepare_resolution(raw(w),digest(w),raw(r),digest(r),origin=origin,as_of='2026-12-25T23:00:00Z',focus={},check_ids=ids,waves=[])

class CurrentGB1(unittest.TestCase):
    def test_v15_historical_exact_request_and_resolution_all_checks_retained(self):
        for name,c in cases().items():
            with self.subTest(name=name):
                req=c['request']; self.assertEqual(digest(req),c['request_sha256'])
                self.assertEqual(digest(c['protected_request']),c['protected_request_sha256']);self.assertEqual(digest(c['resolution']),c['resolution_sha256'])
                with self.assertRaises(ValueError):prepare_req(req,'GB1_SUPPLIED')
                p=prepare_req(req,'FIXTURE') # historical shape only, no receipt provenance or authority
                self.assertEqual(p['original_gb1_request'],req)
                self.assertEqual(p['check_catalog'],req['review_response_schema']['checks'])
                q=resolve(c,list(req['review_response_schema']['checks']))
                self.assertEqual(q['original_resolution'],c['resolution']);self.assertEqual(set(q['checks']),set(p['check_catalog']))
                self.assertTrue(all(not x['resolved'] for x in q['checks'].values()))
                self.assertFalse(q['execution_authorized']);self.assertFalse(q['plan_approved'])
    def test_startup_suballocations_stay_part_of_existing_local_cash_and_no_research(self):
        c=cases()['startup_suballocation'];req=c['request'];p=prepare_req(req)
        q=prepare_checks(raw(req),digest(req),p['workbench_request'],[],['startup:0','startup:1','translation:costs','local:setup_cost'])
        self.assertEqual(q['cash_allocation_contract'],req['review_response_schema']['cash_allocation_contract'])
        for cid in ('startup:0','startup:1'):
            self.assertIn('startup_source',q['checks'][cid]['cash_allocation_requirements']);self.assertIsNone(q['checks'][cid]['task_id'])
        out=resolve(c,['startup:0','startup:1','translation:costs']);self.assertEqual(out['selected_public_context_check_ids'],[])
        spans=[a for row in out['original_resolution']['external_receipt_requirements'] for a in row.get('unverified_cash_allocations',[])]
        self.assertEqual([a['allocation_role'] for a in spans],['STARTUP_SOURCE_SUBALLOCATION_NOT_ADDITIONAL_COST']*2)
        self.assertEqual([a['claim']['amount'] for a in spans],['25','25'])
        for mutation in ('role','drop'):
            changed=copy.deepcopy(c); rec=next(x for x in changed['resolution']['external_receipt_requirements'] if x.get('unverified_cash_allocations'))
            if mutation=='role':rec['unverified_cash_allocations'][0]['allocation_role']='ADDITIONAL_COST'
            else:del rec['unverified_cash_allocations'][0]['allocation_role']
            with self.assertRaises(ValueError):resolve(changed,[])
    def test_capital_and_missing_values_never_import_supported_mapping(self):
        req=cases()['startup_capital']['request'];p=prepare_req(req)
        q=prepare_checks(raw(req),digest(req),p['workbench_request'],[],['startup:0','startup:1'])
        for cid in ('startup:0','startup:1'):
            self.assertEqual(q['checks'][cid]['original_check']['allowed_local_terms'],[])
            self.assertEqual(q['checks'][cid]['route'],'ACTUAL_STARTUP_EXPENSE_AND_CAPITAL_REVIEW_REQUIRED')
        for mutation in ('bad_startup_mapping','missing_allocation','wrong_event','changed_rule','false_permission','missing_permission'):
            bad=copy.deepcopy(req);s=bad['review_response_schema'];checks=s['checks']
            if mutation=='bad_startup_mapping':checks['startup:0']['allowed_local_terms']=['setup_cost']
            elif mutation=='missing_allocation': del s['cash_allocation_contract']['startup_source']
            elif mutation=='wrong_event':s['cash_allocation_contract']['startup_source']['event_ids']=['price']
            elif mutation=='changed_rule':s['cash_allocation_contract']['startup_source']['rule']='Treat as additional cost'
            else:
                cid=next(k for k,v in checks.items() if v.get('allow_supported') is False)
                if mutation=='false_permission':checks[cid]['allow_supported']=True
                else:del checks[cid]['allow_supported']
            bad['fingerprint']=_gb1_digest({k:v for k,v in bad.items() if k!='fingerprint'})
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):prepare_req(bad)
    def test_prior_protocol_replays_only_as_fixture(self):
        case=historical()['shared_counter_and_support'];req=case['protected_request']['current_request']
        prepare_req(req)
        with self.assertRaises(ValueError):prepare_req(req,'GB1_SUPPLIED')
        resolve(case,[])
        with self.assertRaises(ValueError):resolve(case,[],'GB1_SUPPLIED')
