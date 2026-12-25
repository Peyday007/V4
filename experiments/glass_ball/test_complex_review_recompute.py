"""Controlled adversarial complex plan recomputation, no commercial proof."""
import copy
import unittest
import test_fixed_batch_pilot as batch
import test_fixed_recurring_pilot as recurring
from test_plan_integration import fixture,invoke
from test_plan_review_response import shaped
from test_whole_plan_review_integrity import repack
import plan_integration as integration


def requests():
    for mode in ('batch','recurring'):
        for fixed in (False,True):
            s,_,base=fixture()
            p=batch.FixedBatchPilotTest().terms() if mode=='batch' else recurring.terms()
            goal=batch.FixedBatchPilotTest().goal() if mode=='batch' else recurring.g()
            if not fixed:p.pop('pilot_design_contract')
            p.update({k:base[k] for k in ('mechanism','buyer','offer','acquisition','fulfillment','gb2_binding')})
            req=invoke(s,[p],goal)['proposals'][0]['gb2_binding']['source_to_local_translation_request']
            yield mode,fixed,req


class ComplexReviewRecompute(unittest.TestCase):
    def check(self,req,expected):
        result=integration.validate_plan_review_response(req,shaped(req))
        self.assertEqual(result['valid_response'],expected,result.get('reason'))
        self.assertFalse(result['execution_authorized'])

    def test_all_complex_paths_refuse_rehashed_outer_audit_changes(self):
        for mode,fixed,req in requests():
            self.check(req,True)
            for field in ('funding','unused_output','scope','verdict','defensibility','index'):
                with self.subTest(mode=mode,fixed=fixed,field=field):
                    bad=copy.deepcopy(req);a=bad['local_plan_audit']
                    if field=='funding':a['objective_funding_basis']['verified']=True
                    elif field=='unused_output':a['approved_expense']='999999'
                    elif field=='scope':a['scope_contract']['verified']=True
                    elif field=='verdict':a['verdict']='EXECUTION_READY'
                    elif field=='defensibility':a['plan_defensibility']['independent_review']='VERIFIED'
                    else:a['index']=-1
                    bad['local_plan_audit_sha256']=integration.fingerprint(a)
                    self.check(repack(bad),False)

    def test_unmodeled_raw_recurring_cost_or_scope_refused_even_after_binding_rehash(self):
        for mode,fixed,req in requests():
            if mode!='recurring':continue
            for change in ('extra_cost','local_scope'):
                with self.subTest(fixed=fixed,change=change):
                    bad=copy.deepcopy(req);p=bad['proposed_local_inputs']
                    if change=='extra_cost':p['extra_refund_liability']=900000
                    else:p['local_scope']={'currency':'CAD','geography':'Explicit different market','as_of':'2026-12-25'}
                    bad['objective_proposal_fingerprint']=integration.bound_proposal_fingerprint(
                        bad['objective'],p,bad['candidate_packet'],bad['local_reference_binding'])
                    self.check(repack(bad),False)
