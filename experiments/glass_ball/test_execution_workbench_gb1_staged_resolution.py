"""Exact controlled G2 staged resolution and recovery routing; no authentic evidence."""
import copy
import hashlib
import json
import lzma
from pathlib import Path
import unittest

from execution_workbench_gb1 import _gb1_digest
from execution_workbench_gb1_resolution import prepare_resolution
from execution_workbench_gb1_recovery import prepare_recovery_manifest

FIXTURE=Path(__file__).with_name('goal5_g2_staged_resolution_fixture_20261229.json.xz')
AS_OF='2026-12-29T21:00:00Z'


def raw(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()


def bundle():
    return {c['label']:c for c in json.loads(lzma.decompress(FIXTURE.read_bytes()))['cases']}


def route(case):
    w,r=raw(case['protected_request']),raw(case['resolution'])
    return dict(protected_request_json=w.decode(),protected_request_sha256=hashlib.sha256(w).hexdigest(),
                resolution_json=r.decode(),resolution_sha256=hashlib.sha256(r).hexdigest())


def prepare(case,checks=None):
    r=route(case)
    return prepare_resolution(r['protected_request_json'].encode(),r['protected_request_sha256'],
        r['resolution_json'].encode(),r['resolution_sha256'],origin='FIXTURE',as_of=AS_OF,focus={},
        check_ids=list(case['resolution']['checks']) if checks is None else checks,waves=[])


class StagedResolutionTests(unittest.TestCase):
    def test_exact_owner_stage_and_controls_preserve_all_checks(self):
        for name,c in bundle().items():
            with self.subTest(name=name):
                self.assertEqual(route(c)['protected_request_sha256'],c['protected_request_sha256'])
                self.assertEqual(route(c)['resolution_sha256'],c['resolution_sha256'])
                out=prepare(c)
                self.assertEqual(out['status'],c['resolution']['status'])
                self.assertEqual(out['original_protected_request'],c['protected_request'])
                self.assertEqual(out['original_resolution'],c['resolution'])
                self.assertEqual({k:v['original_claim'] for k,v in out['checks'].items()},c['resolution']['checks'])
                self.assertTrue(all(not v['resolved'] for v in out['checks'].values()))
                for flag in ('plan_approved','source_context_authenticated','independent_review_authenticated','execution_authorized'):
                    self.assertIs(out[flag],False)
                if name=='staged_pass':
                    self.assertEqual(out['selected_public_context_check_ids'],[])
                    self.assertTrue(all(v['route']=='CLAIMED_STATUS_PENDING_EXTERNAL_PROOF' for v in out['checks'].values()))
                if name=='staged_contradiction':
                    self.assertEqual(out['status'],'HOLD_CONTRADICTION_REVISE_OR_STOP')
                    self.assertEqual(out['checks']['proof:cash_sequence']['route'],'CONTRADICTION_INDEPENDENT_REVIEW_REQUIRED')
                    self.assertIsNone(out['checks']['proof:cash_sequence']['task_id'])
                if name=='staged_unresolved':
                    self.assertEqual(out['status'],'HOLD_DECISIVE_EVIDENCE_REQUIRED')
                    self.assertFalse(out['original_protected_request']['declared_inputs_complete_for_final_fit_check'])

    def test_staged_pass_receipt_worklist_retains_original_addresses(self):
        c=bundle()['staged_pass'];out=prepare_recovery_manifest([route(c)],[],origin='FIXTURE',as_of=AS_OF)
        required=c['resolution']['external_receipt_requirements']
        # The exact owner's 42 original addresses remain unverified, not silently
        # lost by an incompatible wrapper; empty receipt input cannot release.
        self.assertEqual(len(required),42)
        self.assertEqual(out['manifest']['routes'][0]['receipts'],[])
        self.assertFalse(out['execution_authorized'])
        self.assertEqual(out['status'],'HOLD_MISSING_ORIGINAL_BYTES')
        self.assertEqual(out['missing_count'],len(required))
        self.assertEqual({(x['id'],x['sha256']) for x in out['missing_original_worklist']},
                         {(x['id'],x['sha256']) for x in required})
        self.assertTrue(all(x['receipt_authenticated'] is False for x in out['missing_original_worklist']))

    def test_rehashed_wrong_stage_declarations_or_hold_rejected(self):
        for name in ('staged_pass','staged_unresolved','ordinary'):
            c=bundle()[name]
            for change in ('stage','final_fit','hold'):
                with self.subTest(name=name,change=change):
                    bad=copy.deepcopy(c);w=bad['protected_request'];r=bad['resolution']
                    if change=='stage':
                        w['review_purpose']=r['review_purpose']=('DIAGNOSTIC_POST_PROOF_RECONSTRUCTION_REQUIRED' if name=='ordinary' else 'WHOLE_PLAN_EVIDENCE_REVIEW_INPUT_ONLY')
                    elif change=='final_fit':
                        w['declared_inputs_complete_for_final_fit_check']=r['declared_inputs_complete_for_final_fit_check']=not w['declared_inputs_complete_for_final_fit_check']
                    else:
                        r['status']='HOLD_CLAIMED_PASS_PENDING_EXTERNAL_PROOF' if name!='ordinary' else 'HOLD_STAGED_PROOF_AND_RECONSTRUCTION'
                    w['fingerprint']=_gb1_digest({k:v for k,v in w.items() if k!='fingerprint'})
                    r['protected_request_fingerprint']=w['fingerprint']
                    # Rebind the exact declared response fingerprint too, so
                    # checked rejection is semantic, not merely stale digest.
                    req=w['current_request'];nested={k:{'status':v['claimed_status'],**{x:v[x] for x in ('reason','decisive_next_check','support_evidence','counterevidence','counterevidence_resolution','mapped_local_terms','cash_allocations')}} for k,v in r['checks'].items()}
                    response={'protocol':req['review_response_schema']['response_protocol'],'request_fingerprint':req['fingerprint'],**{k:req[k] for k in ('candidate_packet_fingerprint','objective_proposal_fingerprint','ledger_sha256')},'decision':r['claimed_decision'],'checks':nested,'cheapest_real_world_test':r['cheapest_real_world_test_claim']}
                    r['response_fingerprint']=_gb1_digest({'protocol':'gb1_protected_plan_review_response_v1','protected_request_fingerprint':w['fingerprint'],'plan_review_response':response})
                    with self.assertRaises(ValueError):prepare(bad,[])

if __name__=='__main__':unittest.main()
