"""Exact actual historical dossier/challenge addresses, deliberately not GB2 packets."""
from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from plan_integration import fingerprint, current_candidate_hold
from test_plan_integration import fixture, invoke
from test_historical_candidate_routing import NATIVE

def address(name,digest):
    return {'candidate':name,'packet_fingerprint':digest,'transaction_unit':'unverified historical address'}

def held(name,digest):
    return {'gb2_binding':address(name,digest)}


class HistoricalDossierAddress(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('GOAL2_LATEST_NATIVE_LEDGER'),'exact original native ledger required')
    def test_actual_historical_dossier_and_challenge_addresses(self):
        path=Path(os.environ['GOAL2_LATEST_NATIVE_LEDGER'])
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),NATIVE)
        book=json.loads(raw)['investigations']
        records=[]
        for n,ds in book['dossiers'].items():
            if not ds:continue
            # Every actual retained record, including older and latest.
            for i,d in enumerate(ds):
                records.append((n,fingerprint(d),i,d,ds[-1],None))
            # This is a digest of a challenge, never the whole dossier.
            for digest,count in Counter(d.get('challenge_fingerprint') for d in ds if d.get('challenge_fingerprint')).items():
                records.append((n,digest,None,None,ds[-1],count))
        self.assertEqual(len(records),544)
        with patch('qualification.verify_independent_review',side_effect=AssertionError('No protected review read')):
            result=invoke(path,[held(n,digest) for n,digest,*_ in records])
        i=result['gb2_integration']
        self.assertEqual(i['authenticated_qualified_count'],0)
        self.assertEqual(i['review_packets'],[])
        self.assertIsNone(i['selected_plan'])
        self.assertFalse(result['execution_authorized'])
        counts=Counter();changes=Counter();ambiguous_changed=0
        for (n,digest,index,d,latest,challenge_count),row in zip(records,result['proposals'],strict=True):
            b=row['gb2_binding']
            self.assertEqual(b['status'],'PACKET_NOT_CURRENT')
            h=b['current_candidate_hold']
            a=h['recorded_reference']
            self.assertEqual(h['latest_dossier_sha256'],fingerprint(latest))
            self.assertEqual(h['recorded_verdict'],latest['verdict'])
            self.assertEqual(a['address'],digest)
            self.assertFalse(a['candidate_packet_authenticated'])
            self.assertFalse(a['execution_authorized'])
            self.assertNotIn('protected_plan_review_request',b)
            self.assertNotIn('objective_fit_review_request',b)
            counts[a['status']]+=1
            if d is None:
                self.assertEqual(a['status'],'RETAINED_CHALLENGE_DIGEST_ONLY')
                self.assertEqual(a['matching_challenge_rows'],challenge_count)
                self.assertIsNone(a['matched_dossier'])
                ds=book['dossiers'][n]
                if len({d['verdict'] for d in ds if d.get('challenge_fingerprint')==digest})>1:
                    ambiguous_changed+=1
            else:
                self.assertEqual(a['status'],'EXACT_RETAINED_DOSSIER_DIGEST_NOT_PACKET')
                m=a['matched_dossier']
                self.assertEqual(m['dossier_sha256'],digest)
                self.assertEqual(m['recorded_version'],d['version'])
                self.assertEqual(m['recorded_verdict'],d['verdict'])
                self.assertEqual(m['recorded_reason'],d['reason'])
                self.assertEqual(m['recorded_finished_at'],d.get('finished_at'))
                self.assertEqual(m['ledger_position'],index)
                self.assertEqual(m['is_latest_record'],index==len(book['dossiers'][n])-1)
                self.assertEqual(m['recorded_label_differs_from_latest'],d['verdict']!=latest['verdict'])
                if not m['is_latest_record']:changes[d['verdict'],latest['verdict']]+=1
        self.assertEqual(counts,Counter(EXACT_RETAINED_DOSSIER_DIGEST_NOT_PACKET=433,RETAINED_CHALLENGE_DIGEST_ONLY=111))
        self.assertEqual(sum(changes.values()),323)
        self.assertEqual(changes['ABANDONED','OPEN'],7)
        self.assertEqual(changes['OPEN','ABANDONED'],63)
        self.assertEqual(ambiguous_changed,30)

    def test_unresolved_foreign_and_ambiguous_never_select_old_dossier(self):
        s,p,_=fixture()
        d=s['investigations']['dossiers']['freight'][-1]
        unknown='0'*64
        d2=copy.deepcopy(d);d2['reason']='controlled prior reason';d2['verdict']='ABANDONED'
        s['investigations']['dossiers']['foreign']=[d2]
        foreign=fingerprint(d2)
        for ref in (unknown,foreign):
            with self.subTest(ref=ref):
                h=current_candidate_hold(address('freight',ref),s,{},'ledger')
                a=h['recorded_reference']
                self.assertEqual(a['status'],'UNRESOLVED_NONCURRENT_PACKET_OR_DOSSIER_ADDRESS')
                self.assertIsNone(a['matched_dossier'])
                self.assertFalse(a['candidate_packet_authenticated'])
                self.assertFalse(a['execution_authorized'])
        s['investigations']['dossiers']['freight']=[copy.deepcopy(d),copy.deepcopy(d)]
        h=current_candidate_hold(address('freight',fingerprint(d)),s,{},'ledger')
        a=h['recorded_reference']
        self.assertEqual(a['status'],'AMBIGUOUS_RETAINED_DOSSIER_ADDRESS')
        self.assertIsNone(a['matched_dossier'])
        self.assertFalse(a['execution_authorized'])
        # Current review-ready packet still takes precedence; it is not proof.
        h=current_candidate_hold(address('freight',fingerprint(d)),s,{'freight':p},'ledger')
        self.assertEqual(h['status'],'STALE_PACKET_REFERENCE')
        self.assertEqual(h['current_packet_fingerprint'],p['fingerprint'])
        self.assertFalse(h['execution_authorized'])
        self.assertEqual(h['recorded_reference']['status'],'AMBIGUOUS_RETAINED_DOSSIER_ADDRESS')

if __name__=='__main__':unittest.main()
