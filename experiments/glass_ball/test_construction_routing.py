"""Current native dossier intake and controlled protected review-routing controls."""
import copy
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import qualification
from plan_integration import fingerprint
from test_plan_integration import fixture as plain_fixture, invoke as plain_invoke
from test_candidate_review_bridge import fixture, invoke
from test_candidate_review_set_alignment import two_packets, response, addresses, controlled_authority, transport


class ConstructionRouting(unittest.TestCase):
    def test_current_review_disposition_changes_worksheet_and_does_not_grant_fit(self):
        s,p,proposal,g=fixture()
        before=invoke(s,proposal,g,[])['gb2_integration']['construction_worksheets'][0]
        self.assertEqual(before['status'],'WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_LOCAL_TERMS')
        for decision,status in (
            ('PASS','AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS'),
            ('REJECT','HOLD_CANDIDATE_REJECTED'),
            ('NEEDS_EVIDENCE','HOLD_CANDIDATE_NEEDS_EVIDENCE')):
            with self.subTest(decision=decision),controlled_authority(transport({42:response(p,decision)})):
                out=invoke(s,proposal,g,addresses((p,42)))
                info=out['gb2_integration'];w=info['construction_worksheets'][0]
                self.assertEqual(w['status'],status)
                self.assertEqual(w['candidate_review_receipt_sha256'],fingerprint(info['candidate_review_receipts'][0]))
                self.assertEqual(w['candidate_qualification_authenticated'],decision=='PASS')
                self.assertNotEqual(w['fingerprint'],before['fingerprint'])
                self.assertEqual(w['fingerprint'],fingerprint({k:v for k,v in w.items() if k!='fingerprint'}))
                if decision=='PASS':
                    self.assertIsNone(w['proposal_template']['price'])
                else:
                    self.assertIsNone(w['proposal_template'])
                self.assertFalse(w['independently_verified'])
                self.assertFalse(w['execution_authorized'])
                self.assertIsNone(info['selected_plan'])
                self.assertFalse(out['execution_authorized'])

    def test_unresolved_reference_set_holds_every_worksheet(self):
        s,p,q,proposal,g=two_packets()
        rows={42:response(p,'PASS'),43:response(p,'REJECT')}
        for refs in (addresses((p,42),(q,43)),['bad']):
            with self.subTest(refs=refs),controlled_authority(transport(rows)):
                out=invoke(s,proposal,g,refs)
                info=out['gb2_integration']
                self.assertEqual(info['authenticated_qualified_count'],0)
                self.assertEqual(len(info['construction_worksheets']),2)
                for w in info['construction_worksheets']:
                    self.assertEqual(w['status'],'HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET')
                    self.assertEqual(w['candidate_review_set_sha256'],fingerprint(info['candidate_review_receipts']))
                    self.assertIsNone(w['proposal_template'])
                    self.assertFalse(w['candidate_qualification_authenticated'])
                    self.assertFalse(w['execution_authorized'])

    def test_unknown_and_stale_reference_are_different_holds(self):
        s,p,proposal=plain_fixture()
        b=proposal['gb2_binding']
        stale=dict(proposal,gb2_binding=dict(b,packet_fingerprint='a'*64))
        unknown=dict(proposal,gb2_binding=dict(b,candidate='not_a_candidate'))
        uninvestigated=copy.deepcopy(s)
        uninvestigated['investigations']['candidates']['new_candidate']={}
        missing=dict(proposal,gb2_binding=dict(b,candidate='new_candidate'))
        out=plain_invoke(uninvestigated,[stale,unknown,missing])
        a,b,c=[p['gb2_binding'] for p in out['proposals']]
        self.assertEqual([x['status'] for x in (a,b,c)],['PACKET_NOT_CURRENT']*3)
        self.assertEqual(a['current_candidate_hold']['status'],'STALE_PACKET_REFERENCE')
        self.assertEqual(a['current_candidate_hold']['current_packet_fingerprint'],p['fingerprint'])
        self.assertEqual(b['current_candidate_hold']['status'],'CANDIDATE_NOT_IN_LEDGER')
        self.assertEqual(c['current_candidate_hold']['status'],'CURRENT_CANDIDATE_NOT_INVESTIGATED')
        self.assertFalse(out['execution_authorized'])

    @unittest.skipUnless(os.environ.get('GOAL2_LATEST_NATIVE_LEDGER'),'Explicit immutable native ledger required')
    def test_real_dossier_hold_preserves_actual_objection(self):
        path=Path(os.environ['GOAL2_LATEST_NATIVE_LEDGER'])
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'4b8917c9e14652c0419a727da2bec0cf93a9b9bbb82620757aa944a74da17d0d')
        s=json.loads(raw)
        name='business_license_renewal_assistance'
        d=s['investigations']['dossiers'][name][-1]
        _,_,proposal=plain_fixture()
        proposal=dict(proposal,gb2_binding={'candidate':name,'packet_fingerprint':d['challenge_fingerprint'],'transaction_unit':d['model']['unit']})
        with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('No reviewer calls'),create=True):
            out=plain_invoke(path,[proposal])
        link=out['proposals'][0]['gb2_binding']
        self.assertEqual(link['status'],'PACKET_NOT_CURRENT')
        hold=link['current_candidate_hold']
        self.assertEqual(hold['status'],'CURRENT_DOSSIER_NOT_REVIEW_READY')
        self.assertEqual(hold['latest_dossier_sha256'],fingerprint(d))
        self.assertEqual(hold['recorded_verdict'],d['verdict'])
        self.assertEqual(hold['recorded_reason'],d['reason'])
        self.assertEqual(hold['recorded_decisive_gap'],d['model'].get('decisive_gap'))
        self.assertEqual(hold['ledger_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertNotIn('objective_fit_review_request',link)
        self.assertFalse(link['independently_verified'])
        self.assertFalse(out['execution_authorized'])
        self.assertIsNone(out['gb2_integration']['selected_plan'])
