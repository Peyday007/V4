"""Actual immutable native ledger; controlled stale dossier addresses, never packets."""
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import investigation as inv
from plan_integration import fingerprint, current_candidate_hold
from test_plan_integration import fixture, invoke

NATIVE='4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d'


def held_proposal(name,d):
    # Deliberately incomplete, explicit historical dossier reference, NOT a
    # qualified candidate or a reconstructed proposal with invented economics.
    return {'gb2_binding':{'candidate':name,'packet_fingerprint':fingerprint(d),
                           'transaction_unit':(d.get('model') or {}).get('unit') or 'historical unverified unit'}}


class HistoricalCandidateRouting(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('GOAL2_LATEST_NATIVE_LEDGER'),'exact original native ledger required')
    def test_actual_native_historical_routes(self):
        path=Path(os.environ['GOAL2_LATEST_NATIVE_LEDGER'])
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),NATIVE)
        s=json.loads(raw);book=s['investigations']
        names=[n for n,ds in book['dossiers'].items() if ds]
        self.assertEqual(len(names),110)
        proposals=[held_proposal(n,book['dossiers'][n][-1]) for n in names]
        with patch('qualification.verify_independent_review',side_effect=AssertionError('No protected review read')):
            out=invoke(path,proposals)
        self.assertEqual(out['gb2_integration']['authenticated_qualified_count'],0)
        self.assertEqual(out['gb2_integration']['review_packets'],[])
        self.assertIsNone(out['gb2_integration']['selected_plan'])
        self.assertFalse(out['execution_authorized'])
        counts=Counter();routed={}
        for n,row in zip(names,out['proposals']):
            b=row['gb2_binding'];h=b['current_candidate_hold'];d=book['dossiers'][n][-1]
            self.assertEqual(b['status'],'PACKET_NOT_CURRENT')
            self.assertEqual(h['latest_dossier_sha256'],fingerprint(d))
            self.assertEqual(h['recorded_verdict'],d['verdict'])
            self.assertFalse(h['execution_authorized'])
            self.assertNotIn('protected_plan_review_request',b)
            self.assertNotIn('objective_fit_review_request',b)
            # G1 existing compatibility and reopen policy remains sole owner.
            co=inv.compatible_dossiers(book['candidates'][n],book['dossiers'][n])
            reason=inv.reopen_reason(book['candidates'][n],co,book.get('standing'))
            r=h.get('g1_recheck_context')
            self.assertIsNotNone(r,n)
            self.assertEqual(r['reopen_reason'],reason)
            self.assertEqual(r['compatible_dossier_sha256'],fingerprint(co[-1]) if co else None)
            self.assertEqual(r['current_compatible_dossier_count'],len(inv.current(co)))
            self.assertFalse(r['candidate_qualification_authenticated'])
            self.assertFalse(r['execution_authorized'])
            counts[r['status']]+=1;routed[n]=r
        self.assertEqual(counts['G1_HISTORICAL_REJECTION_RECHECK_REQUIRED'],28)
        self.assertEqual(counts['G1_RECORDED_ABANDONMENT_NO_KNOWN_REOPEN'],1)
        self.assertEqual(counts['G1_HISTORICAL_PROFILE_OR_VERSION_RECHECK_REQUIRED'],21)
        self.assertEqual(routed['awning_installation']['reopen_reason'],'previous rejection depended on unverified cost or quantity assumptions')
        self.assertEqual(routed['parking_lot_sealcoat_service']['reopen_reason'],'previous rejection used an unverified or mismatched buyer price')
        self.assertEqual(routed['deck_gazebo_build']['status'],'G1_RECORDED_ABANDONMENT_NO_KNOWN_REOPEN')
        self.assertEqual(routed['dog_poop_removal']['status'],'G1_RECORDED_PARKED')
        self.assertEqual(routed['business_license_renewal_assistance']['status'],'G1_CURRENT_DOSSIER_UNQUALIFIED')
        self.assertEqual(routed['boiler_annual_safety_inspection']['status'],'G1_HISTORICAL_PROFILE_OR_VERSION_RECHECK_REQUIRED')

    def test_inapplicable_scope_and_current_packet_precedence(self):
        s,p,_=fixture();d=s['investigations']['dossiers']['freight'][-1]
        original=copy.deepcopy(d)
        d['economic_profile']='legacy_home_service'
        d['verdict']='ABANDONED'
        request=held_proposal('freight',d)['gb2_binding']
        hold=current_candidate_hold(request,s,{},'ledger')
        self.assertEqual(hold['g1_recheck_context']['status'],'G1_HISTORICAL_PROFILE_OR_VERSION_RECHECK_REQUIRED')
        self.assertIsNone(hold['g1_recheck_context']['compatible_dossier_sha256'])
        self.assertFalse(hold['execution_authorized'])
        s['investigations']['dossiers']['freight']=[original]
        out=current_candidate_hold(request,s,{'freight':p},'ledger')
        self.assertEqual(out['status'],'STALE_PACKET_REFERENCE')
        self.assertNotIn('g1_recheck_context',out)

if __name__=='__main__':unittest.main()
