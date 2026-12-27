"""Exact paired offline GB1 replay: native retained research + controlled bindings and reviewer transport."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from goal2_complex_terminal_replay import PINS, blob

PARENT = {'plan_integration.py':'684d45a2a2258e228ba1bf04f1acd4112e8fc51b',
          'runtime.py':'83370bc4861089ed26683196d620c6aef370d277',
          'qualification.py':'6a657681cb401424fbe70f67a2f75f4db7484254',
          'investigation.py':'feea29fa9504e6998e8e78430554617ad76832f7'}

def worker(source, ledgers):
    sys.path.insert(0,str(source.resolve()))
    from unittest.mock import patch
    import qualification
    from plan_integration import fingerprint
    from test_plan_integration import invoke as plain, fixture as plain_fixture
    from test_candidate_review_bridge import invoke,fixture
    from test_candidate_review_set_alignment import two_packets,response,addresses,transport,controlled_authority
    actual=[]
    for path in ledgers:
        assert hashlib.sha256(path.read_bytes()).hexdigest()==PINS[path.name]
        o=plain(path);i=o['gb2_integration']
        assert not i['review_packets'] and not i['authenticated_qualified_count'] and i['selected_plan'] is None and not o['execution_authorized']
        actual.append(dict(ledger_sha256=PINS[path.name],result_sha256=fingerprint(o),
                           review_packets=0,qualified=0,selected_plan=None,execution_authorized=False))
    native=next(p for p in ledgers if p.name=='native-current-62d5.json')
    state=json.loads(native.read_bytes()); name='business_license_renewal_assistance'
    d=state['investigations']['dossiers'][name][-1]
    _,_,proposal=plain_fixture()
    binding=dict(candidate=name,packet_fingerprint=d['challenge_fingerprint'],transaction_unit=d['model']['unit'])
    with patch.object(qualification,'verify_independent_review',side_effect=AssertionError('No reviewer calls'),create=True):
        o=plain(native,[dict(proposal,gb2_binding=binding)])
    link=o['proposals'][0]['gb2_binding']
    assert link['status']=='PACKET_NOT_CURRENT' and not link['execution_authorized']
    assert not o['gb2_integration']['authenticated_qualified_count'] and o['gb2_integration']['selected_plan'] is None and not o['execution_authorized']
    actual_bound=dict(ledger_sha256=PINS[native.name],dossier_sha256=fingerprint(d),recorded_reason=d['reason'],
                      recorded_verdict=d['verdict'],recorded_gap=d['model'].get('decisive_gap'),
                      controlled_binding=binding,result_sha256=fingerprint(o),binding=link)
    s,p,proposal,g=fixture()
    def row(o):
        i=o['gb2_integration']
        assert i['selected_plan'] is None and not o['execution_authorized']
        return dict(qualified=i['authenticated_qualified_count'],selected_plan=None,execution_authorized=False,
                    worksheets=[dict(status=w['status'],fingerprint=w['fingerprint'],has_template=w['proposal_template'] is not None,
                                     candidate_qualification_authenticated=w.get('candidate_qualification_authenticated',False),
                                     candidate_review_receipt_sha256=w.get('candidate_review_receipt_sha256'),
                                     candidate_review_set_sha256=w.get('candidate_review_set_sha256')) for w in i['construction_worksheets']])
    routes={'pending':row(invoke(s,proposal,g,[]))}
    for decision in ('PASS','REJECT','NEEDS_EVIDENCE'):
        with controlled_authority(transport({42:response(p,decision)})):
            routes[decision]=row(invoke(s,proposal,g,addresses((p,42))))
    s,p,q,proposal,g=two_packets()
    with controlled_authority(transport({42:response(p,'PASS'),43:response(p,'REJECT')})):
        routes['mixed_held']=row(invoke(s,proposal,g,addresses((p,42),(q,43))))
        routes['malformed_held']=row(invoke(s,proposal,g,['bad']))
    return dict(actual=actual,actual_bound=actual_bound,controlled_routes=routes)

def main(parent,ledgers):
    here=Path(__file__).resolve().parent
    assert {n:blob(parent/n) for n in PARENT}==PARENT
    def run(src):
        return json.loads(subprocess.run([sys.executable,__file__,'--worker',str(src),*map(str,ledgers)],check=True,capture_output=True,text=True).stdout)
    before,after=run(parent),run(here)
    assert before['actual']==after['actual']
    b,a=before['actual_bound'],after['actual_bound']
    assert 'current_candidate_hold' not in b['binding']
    hold=a['binding']['current_candidate_hold']
    assert hold['latest_dossier_sha256']==a['dossier_sha256']==b['dossier_sha256']
    assert hold['recorded_reason']==a['recorded_reason']==b['recorded_reason']
    assert hold['recorded_decisive_gap']==a['recorded_gap']
    r0,r1=before['controlled_routes'],after['controlled_routes']
    assert r0['pending']==r1['pending']
    for decision,status in [('PASS','AUTHENTICATED_CANDIDATE_AWAITING_LOCAL_TERMS'),('REJECT','HOLD_CANDIDATE_REJECTED'),
                            ('NEEDS_EVIDENCE','HOLD_CANDIDATE_NEEDS_EVIDENCE'),('mixed_held','HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET'),
                            ('malformed_held','HOLD_UNRESOLVED_PROTECTED_REVIEW_REFERENCE_SET')]:
        assert r0[decision]['qualified']==r1[decision]['qualified']
        for x,y in zip(r0[decision]['worksheets'],r1[decision]['worksheets']):
            assert x['status']=='WAITING_FOR_AUTHENTICATED_CANDIDATE_REVIEW_AND_LOCAL_TERMS' and x['has_template']
            assert y['status']==status and y['has_template']==(decision=='PASS') and x['fingerprint']!=y['fingerprint']
    return dict(protocol='goal2_construction_routing_replay_v1',classification=__doc__,
                parent_blobs=PARENT,new_plan_integration_blob=blob(here/'plan_integration.py'),
                before=before,after=after)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--worker',action='store_true');p.add_argument('parent',type=Path)
    p.add_argument('ledgers',type=Path,nargs=3);a=p.parse_args()
    print(json.dumps(worker(a.parent,a.ledgers) if a.worker else main(a.parent,a.ledgers),sort_keys=True,indent=2))
