"""Read-only replay of archived E-2 PLAN/LEDGER and actual unqualified GB2 ledger.

Run with --archive directory containing the four original V5 archive files and
--ledger the immutable paid GB2 ledger. No contacts, payment, rental, or model.
"""
import argparse
import hashlib
import itertools
import json
from decimal import Decimal
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

from test_preproof_work_exposure import GOAL, HISTORICAL, audit
from test_plan_integration import invoke

PINNED={
    'PLAN.md':'4cf607405f19aff724549bfc4554cf7799147a70',
    'LEDGER.md':'af7d413dedaaeba706a3dcdeed4db1d5af41d6cf',
    'ledger.py':'c1c3b2e84e737f6489071dd9f35feb332bcc634a',
    'ledger-output.txt':'082b7e6145deeba3dd521d6f63a18804668cc332',
}
LEDGER_SHA='60f78683cc69f4943c3168d4786090ba37df5f8e4bcd8986c90f50d855e48385'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def run(archive,ledger):
    hashes={name:blob((archive/name).read_bytes()) for name in PINNED}
    assert hashes==PINNED,(hashes,PINNED)
    assert sha(ledger.read_bytes())==LEDGER_SHA
    # The pinned historical script has no external effects. Replay its exact
    # output and compare every sensitivity cell against the original formula.
    output=subprocess.check_output([sys.executable,str(archive/'ledger.py')])
    assert output==(archive/'ledger-output.txt').read_bytes()
    historical=runpy.run_path(str(archive/'ledger.py'))
    rows=[]
    for review,recheck,rounds in itertools.product((75,95,120),(0,25,40),(1,2,3)):
        raw=dict(HISTORICAL,maximum_attempted_intakes=2,review_cost_per_attempt=review,
                 revision_scope='BOUNDED',revision_round_limit=rounds,
                 revision_cost_per_round=recheck+3)
        # Archive's two-order sensitivity is not an actual intake cap.
        _,p=audit(raw)
        a=p['conditional_preproof_work_audit']
        orig=Decimal(str(historical['proof_stage_exposure'](review,recheck,rounds)))
        actual=Decimal(a['maximum_preproof_commitment'])
        assert actual==orig
        assert Decimal(a['maximum_no_payment_loss'])==orig-10
        assert a['preproof_cap_fits']==(orig<=300)
        assert a['cash_backing_fits'] is None
        assert a['status']==('HOLD_COMMITMENT_EXCEEDS_CAP_OR_CASH' if orig>300
                             else 'HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE')
        rows.append({'review_fee':review,'external_recheck_fee':recheck,'assumed_rounds':rounds,
                     'original_exposure':str(orig),'recomputed_exposure':str(actual),
                     'maximum_no_payment_loss':a['maximum_no_payment_loss'],
                     'preproof_cap_fits':a['preproof_cap_fits'],'cash_backing_fits':a['cash_backing_fits'],
                     'status':a['status']})
    proposals=[{'mechanism':'Archived E-2 service (unverified original terms)',
                'preproof_work_contract':HISTORICAL}]
    with patch('qualification.verify_independent_review',side_effect=AssertionError('no review reads'),create=True) as gate:
        result=invoke(ledger,proposals,GOAL)
        gate.assert_not_called()
    a=result['proposals'][0];integration=result['gb2_integration']
    assert a['conditional_preproof_work_audit']['status']=='HOLD_INCOMPLETE_OR_UNBOUNDED_EXPOSURE'
    assert not integration['review_packets'] and integration['authenticated_qualified_count']==0
    assert integration['selected_plan'] is None and not result['execution_authorized']
    assert 'conditional_cash' not in a and 'protected_plan_review_request' not in a['gb2_binding']
    return {'authority':'ACTUAL ARCHIVED PLANNING INPUT AND ORIGINAL LEDGER FORMULA; NOT MARKET OUTCOMES',
            'archive':'Peyday007/V5/fast-cash/10k/2026-11-26-v5','git_blobs':hashes,
            'exact_original_output_sha256':sha(output),'actual_paid_gb2_ledger_sha256':LEDGER_SHA,
            'actual_paid_gb2_run':'51752576246','actual_paid_gb2_artifact':'17835818673',
            'original_terms_audit':a['conditional_preproof_work_audit'],
            'historical_sensitivity_authority':'27 original hypothetical two-order scenarios, no actual intake caps, cash balances or spend asserted',
            'matched_commitment_cases':len(rows),'within_preproof_cap_count':sum(x['preproof_cap_fits'] for x in rows),
            'exceeds_preproof_cap_count':sum(not x['preproof_cap_fits'] for x in rows),
            'cases':rows,'gb1_verdict':result['verdict'],'plan_defensibility':a['plan_defensibility'],
            'review_packets':len(integration['review_packets']),
            'authenticated_qualified_count':integration['authenticated_qualified_count'],
            'selected_plan':integration['selected_plan'],'protected_review_reads':0,
            'execution_authorized':result['execution_authorized']}


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--archive',type=Path,required=True)
    cli.add_argument('--ledger',type=Path,required=True)
    print(json.dumps(run(**vars(cli.parse_args())),indent=2))
